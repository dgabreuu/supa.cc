import os
import re
import shutil
import stat
import sys
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Mapping, Optional, Sequence

from .auth import (ACCESS_TOKEN_PREFIX, AuthFailureCode, AuthResult, CommandResult,
                   contains_pat, is_access_token_body_character, normalize_exit_code)
from .models import Account
from .process import OutputSink, ProcessState, STREAM_SAMPLE_LIMIT, run_process


def _is_windows() -> bool:
    return os.name == "nt"


def _requires_path_execution() -> bool:
    return _is_windows() or sys.platform == "darwin"


_CANONICAL_HOMEBREW_CELLARS = {
    "/opt/homebrew/Cellar",
    "/usr/local/Cellar",
}


def _allowed_homebrew_cellar_ancestor(path: str, ancestor: str, metadata) -> bool:
    if ancestor not in _CANONICAL_HOMEBREW_CELLARS:
        return False
    if metadata.st_uid != os.getuid() or metadata.st_mode & stat.S_IWOTH:
        return False
    relative = os.path.relpath(path, ancestor)
    return not relative.startswith("..") and len(relative.split(os.sep)) >= 3


def _has_trusted_path_ancestors(path: str) -> bool:
    current = os.path.dirname(path)
    while current:
        try:
            metadata = os.lstat(current)
        except OSError:
            return False
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid not in {
            os.getuid(),
            0,
        }:
            return False
        if metadata.st_mode & stat.S_IWOTH:
            return False
        if metadata.st_mode & stat.S_IWGRP and not _allowed_homebrew_cellar_ancestor(
            path, current, metadata
        ):
            return False
        parent = os.path.dirname(current)
        if parent == current:
            return True
        current = parent
    return False


BinaryResolver = Callable[[str], Optional[str]]
AUTH_VALIDATION_TIMEOUT_SECONDS = 30
MINIMUM_VERSION = (2, 109, 1)
MINIMUM_VERSION_TEXT = ".".join(str(part) for part in MINIMUM_VERSION)
_SENSITIVE_ARGUMENTS = ("--token", "--access-token")
_SCOPED_BLOCKED_COMMANDS = frozenset({"login", "logout"})
_SCOPED_GLOBAL_VALUE_FLAGS = frozenset({
    "--workdir",
    "--output",
    "--output-format",
    "--log-level",
    "--completions",
    "--dns-resolver",
    "--agent",
    "--network-id",
})
_SCOPED_GLOBAL_SHORT_VALUE_FLAGS = frozenset({"-o"})
_SCOPED_GLOBAL_BOOLEAN_FLAGS = frozenset({
    "--debug",
    "--experimental",
    "--yes",
    "--create-ticket",
    "-h",
    "--help",
    "-v",
    "--version",
})
_SCOPED_UNKNOWN_FLAG_MESSAGE = (
    "Unrecognized global flags are not allowed with --account."
)
_SCOPED_SESSION_COMMAND_MESSAGE = (
    "This command changes the machine-global Supabase CLI session. "
    "Use 'supa.cc switch <name>' to change the active account."
)
_VERSION_LINE = re.compile(r"^(?:supabase\s+version\s+)?(\d+)\.(\d+)\.(\d+)$", re.IGNORECASE)
_UNAUTHORIZED = re.compile(r"(?<!\d)401(?!\d)|\bunauthorized\b", re.IGNORECASE)
_KEYCHAIN_CONTEXT_MARKERS = (
    "keychain",
    "keyring",
    "credential store",
    "credential-store",
)
_KEYCHAIN_DENIAL_MARKERS = (
    "access denied",
    "authorization denied",
    "interaction is not allowed",
    "not authorized",
    "permission denied",
    "user canceled",
    "user cancelled",
)
_MARKERS = {
    AuthFailureCode.TOKEN_MISSING: ("access token not provided", "access token is not provided", "missing access token", "supabase_access_token is not set"),
    AuthFailureCode.TOKEN_REJECTED: ("invalid access token",),
    AuthFailureCode.ENVIRONMENT_BLOCKED: (
        "read-only file system",
    ),
    AuthFailureCode.NETWORK_FAILURE: ("connection refused", "connection reset", "could not resolve", "network is unreachable", "no such host", "temporary failure", "timed out", "timeout", "tls handshake"),
    AuthFailureCode.CLI_INCOMPATIBLE: ("unknown command", "unknown flag", "unrecognized command"),
    AuthFailureCode.PROFILE_MISMATCH: ("profile mismatch",),
    AuthFailureCode.API_AUTH_FAILED: (
        "authentication failed",
        "authentication error",
        "permission denied",
        "eperm",
        "operation not permitted",
    ),
}
_PRECEDENCE = (
    AuthFailureCode.TOKEN_REJECTED,
    AuthFailureCode.KEYCHAIN_PERMISSION_DENIED,
    AuthFailureCode.TOKEN_MISSING,
    AuthFailureCode.ENVIRONMENT_BLOCKED,
    AuthFailureCode.NETWORK_FAILURE,
    AuthFailureCode.CLI_INCOMPATIBLE,
    AuthFailureCode.PROFILE_MISMATCH,
    AuthFailureCode.API_AUTH_FAILED,
)
_MESSAGES = {
    AuthFailureCode.TOKEN_MISSING: "An access token was not provided to the Supabase CLI.",
    AuthFailureCode.TOKEN_REJECTED: "The token was rejected by the Supabase API.",
    AuthFailureCode.KEYCHAIN_PERMISSION_DENIED: "The native credential store did not authorize the Supabase CLI session.",
    AuthFailureCode.ENVIRONMENT_BLOCKED: "The environment blocked Supabase CLI execution.",
    AuthFailureCode.NETWORK_FAILURE: "Unable to connect to the Supabase API.",
    AuthFailureCode.CLI_INCOMPATIBLE: "The installed Supabase CLI version is incompatible.",
    AuthFailureCode.PROFILE_MISMATCH: "The Supabase CLI profile does not match the selected account.",
    AuthFailureCode.API_AUTH_FAILED: "The Supabase API could not authenticate the account.",
    AuthFailureCode.COMMAND_FAILED: "The Supabase CLI could not complete the command.",
    AuthFailureCode.NATIVE_LOGIN_FAILED: "The Supabase CLI could not persist the native session.",
    AuthFailureCode.NATIVE_VERIFICATION_FAILED: "The Supabase CLI could not recover its persisted session.",
    AuthFailureCode.NATIVE_LOGOUT_FAILED: "The Supabase CLI could not end the native session.",
}


class SupabaseCLICompatibilityState(str, Enum):
    COMPATIBLE = "compatible"
    MISSING = "missing"
    INCOMPATIBLE = "incompatible"
    BLOCKED = "blocked"
    NOT_CHECKED = "not_checked"


@dataclass(frozen=True)
class SupabaseCLICompatibility:
    state: SupabaseCLICompatibilityState
    minimum_version: str
    version: Optional[str]
    result: AuthResult


def _contains_keychain_denial(normalized: str) -> bool:
    return any(marker in normalized for marker in _KEYCHAIN_CONTEXT_MARKERS) and any(
        marker in normalized for marker in _KEYCHAIN_DENIAL_MARKERS
    )


def _contains_local_io_denial(normalized: str) -> bool:
    native = re.search(
        r"(?:eperm|eacces|operation not permitted|permission denied)"
        r"[^\r\n]{0,120},\s*(?:open|mkdir|unlink|rename|stat)\b",
        normalized,
    )
    prose = re.search(
        r"(?:operation not permitted|permission denied)[^\r\n]{0,80}"
        r"\bwhile\s+(?:opening|writing|reading|creating)\b",
        normalized,
    )
    return native is not None or prose is not None


class _StreamingPATRedactor:
    def __init__(self):
        self.pending, self.inside = "", False

    def feed(self, text, final=False):
        output = []
        data = self.pending + text if self.pending else text
        self.pending = ""
        position = 0

        if self.inside:
            while position < len(data) and is_access_token_body_character(
                data[position]
            ):
                position += 1
            if position == len(data):
                if final:
                    output.append("[REDACTED]")
                    self.inside = False
                return "".join(output)
            output.append("[REDACTED]")
            self.inside = False

        while position < len(data):
            candidate = data.find(ACCESS_TOKEN_PREFIX, position)
            if candidate < 0:
                remainder = data[position:]
                retained = 0
                if not final:
                    for size in range(
                        min(len(remainder), len(ACCESS_TOKEN_PREFIX) - 1),
                        0,
                        -1,
                    ):
                        if remainder.endswith(ACCESS_TOKEN_PREFIX[:size]):
                            retained = size
                            break
                if retained:
                    output.append(remainder[:-retained])
                    self.pending = remainder[-retained:]
                else:
                    output.append(remainder)
                break

            output.append(data[position:candidate])
            position = candidate + len(ACCESS_TOKEN_PREFIX)
            while position < len(data) and is_access_token_body_character(
                data[position]
            ):
                position += 1
            if position == len(data):
                self.inside = True
                if final:
                    output.append("[REDACTED]")
                    self.inside = False
                break
            output.append("[REDACTED]")

        if final:
            if self.pending:
                output.append(self.pending)
            self.pending, self.inside = "", False
        return "".join(output)


def _redact(text):
    redactor = _StreamingPATRedactor()
    return redactor.feed(text, final=True)


def _parse_version(stdout, stderr):
    for line in (stdout + "\n" + stderr).splitlines():
        match = _VERSION_LINE.fullmatch(line.strip())
        if match:
            return tuple(map(int, match.groups()))
    return None


class _FailureObserver:
    def __init__(self):
        self.tails, self.codes = {}, set()

    def feed(self, stream, text):
        normalized = self.tails.get(stream, "") + text.lower()
        if _UNAUTHORIZED.search(normalized):
            self.codes.add(AuthFailureCode.TOKEN_REJECTED)
        if _contains_keychain_denial(normalized):
            self.codes.add(AuthFailureCode.KEYCHAIN_PERMISSION_DENIED)
        if _contains_local_io_denial(normalized):
            self.codes.add(AuthFailureCode.ENVIRONMENT_BLOCKED)
        for code, markers in _MARKERS.items():
            if any(marker in normalized for marker in markers):
                self.codes.add(code)
        self.tails[stream] = normalized[-128:]

    def result(self):
        return next((code for code in _PRECEDENCE if code in self.codes), None)


def _contains_sensitive_argument(arguments: Sequence[str]) -> bool:
    for argument in arguments:
        lowered = argument.lower()
        if argument.startswith(ACCESS_TOKEN_PREFIX) or contains_pat(argument):
            return True
        if any(lowered == option or lowered.startswith(f"{option}=") for option in _SENSITIVE_ARGUMENTS):
            return True
    return False


def _contains_profile_override(arguments: Sequence[str]) -> bool:
    for argument in arguments:
        lowered = argument.lower()
        if lowered == "--profile" or lowered.startswith("--profile="):
            return True
    return False


def _scoped_invocation(arguments: Sequence[str]) -> tuple[Optional[str], Optional[str]]:
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--":
            return None, None
        if not argument.startswith("-") or argument == "-":
            return argument, None
        name, separator, _value = argument.partition("=")
        if name in _SCOPED_GLOBAL_VALUE_FLAGS:
            if separator:
                index += 1
            elif index + 1 < len(arguments):
                index += 2
            else:
                return None, argument
            continue
        if argument in _SCOPED_GLOBAL_BOOLEAN_FLAGS:
            index += 1
            continue
        shorthand = next(
            (
                flag
                for flag in _SCOPED_GLOBAL_SHORT_VALUE_FLAGS
                if argument.startswith(flag) and not argument.startswith("--")
            ),
            None,
        )
        if shorthand is not None:
            if argument == shorthand:
                if index + 1 >= len(arguments):
                    return None, argument
                index += 2
            else:
                index += 1
            continue
        return None, argument
    return None, None


def _pinned_scoped_arguments(arguments: Sequence[str]) -> list[str]:
    if "--" in arguments:
        index = arguments.index("--")
        return [*arguments[:index], "--profile", "supabase", *arguments[index:]]
    return [*arguments, "--profile", "supabase"]


class SupabaseCLI:
    def __init__(self, binary_resolver: Optional[BinaryResolver] = None,
                 validation_timeout_seconds: float = AUTH_VALIDATION_TIMEOUT_SECONDS,
                 base_environment: Optional[Mapping[str, str]] = None):
        resolver = binary_resolver or shutil.which
        try:
            resolved = resolver("supabase")
        except OSError:
            resolved = None
        self.supabase_cli_invoked = os.path.abspath(resolved) if resolved else None
        self.supabase_cli = os.path.realpath(self.supabase_cli_invoked) if self.supabase_cli_invoked else None
        self.validation_timeout_seconds = validation_timeout_seconds
        self._base_environment = dict(
            os.environ if base_environment is None else base_environment
        )

    def is_installed(self) -> bool:
        return self.supabase_cli is not None

    @staticmethod
    def _is_trusted(metadata):
        return (stat.S_ISREG(metadata.st_mode) and metadata.st_uid in {os.getuid(), 0}
                and bool(metadata.st_mode & stat.S_IXUSR)
                and not metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH))

    def _open_binary(self):
        if self.supabase_cli is None:
            return None, CommandResult.failure(AuthFailureCode.CLI_NOT_FOUND, "Supabase CLI not found.")
        if _is_windows():
            descriptor = None
            try:
                resolved = os.path.realpath(self.supabase_cli)
                before = os.stat(resolved, follow_symlinks=False)
                descriptor = os.open(resolved, os.O_RDONLY)
                opened = os.fstat(descriptor)
                current = os.stat(resolved, follow_symlinks=False)
                if (
                    not stat.S_ISREG(before.st_mode)
                    or not stat.S_ISREG(opened.st_mode)
                    or not os.path.samestat(before, opened)
                    or not os.path.samestat(opened, current)
                ):
                    raise PermissionError
                return (descriptor, resolved), None
            except (FileNotFoundError, PermissionError, OSError):
                if descriptor is not None:
                    os.close(descriptor)
                return None, CommandResult.failure(
                    AuthFailureCode.ENVIRONMENT_BLOCKED,
                    _MESSAGES[AuthFailureCode.ENVIRONMENT_BLOCKED],
                )
        if os.name != "posix":
            return None, CommandResult.failure(AuthFailureCode.ENVIRONMENT_BLOCKED, _MESSAGES[AuthFailureCode.ENVIRONMENT_BLOCKED])
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(self.supabase_cli, flags)
        except FileNotFoundError:
            return None, CommandResult.failure(AuthFailureCode.CLI_NOT_FOUND, "Supabase CLI not found.")
        except (PermissionError, OSError):
            return None, CommandResult.failure(AuthFailureCode.ENVIRONMENT_BLOCKED, _MESSAGES[AuthFailureCode.ENVIRONMENT_BLOCKED])
        try:
            opened = os.fstat(descriptor)
            current = os.stat(self.supabase_cli, follow_symlinks=False)
            if not self._is_trusted(opened) or not os.path.samestat(opened, current):
                raise PermissionError
            if sys.platform == "darwin" and not _has_trusted_path_ancestors(
                self.supabase_cli
            ):
                raise PermissionError
            descriptor_root = "/proc/self/fd" if os.path.isdir("/proc/self/fd") else "/dev/fd"
            descriptor_path = f"{descriptor_root}/{descriptor}"
            if not os.path.exists(descriptor_root):
                raise PermissionError
            execution_path = self.supabase_cli if _requires_path_execution() else descriptor_path
            return (descriptor, execution_path), None
        except (FileNotFoundError, PermissionError, OSError):
            os.close(descriptor)
            return None, CommandResult.failure(AuthFailureCode.ENVIRONMENT_BLOCKED, _MESSAGES[AuthFailureCode.ENVIRONMENT_BLOCKED])

    @staticmethod
    def _require_same_binary(descriptor, path):
        opened = os.fstat(descriptor)
        current = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(opened, current):
            raise PermissionError

    def _run(self, arguments, env, stdout_sink=lambda _chunk: None, stderr_sink=lambda _chunk: None,
             sample_limit=STREAM_SAMPLE_LIMIT, timeout_seconds=None):
        opened, failure = self._open_binary()
        if failure is not None:
            return failure
        descriptor, descriptor_path = opened
        stdout_redactor, stderr_redactor = _StreamingPATRedactor(), _StreamingPATRedactor()
        observer = _FailureObserver()

        def publish(stream, redactor, sink, chunk):
            observer.feed(stream, chunk)
            sanitized = redactor.feed(chunk)
            if sanitized:
                sink(sanitized)

        try:
            process_result = run_process(
                [descriptor_path, *arguments], env,
                lambda chunk: publish("stdout", stdout_redactor, stdout_sink, chunk),
                lambda chunk: publish("stderr", stderr_redactor, stderr_sink, chunk),
                sample_limit, timeout_seconds,
                pass_fds=(descriptor,)
                if descriptor is not None and not _requires_path_execution()
                else (),
                pre_spawn_check=(
                    lambda: self._require_same_binary(descriptor, descriptor_path)
                )
                if descriptor is not None and _requires_path_execution()
                else None,
            )
            stdout_tail, stderr_tail = stdout_redactor.feed("", final=True), stderr_redactor.feed("", final=True)
            if stdout_tail:
                stdout_sink(stdout_tail)
            if stderr_tail:
                stderr_sink(stderr_tail)
            return self._command_result(process_result, observer.result())
        finally:
            if descriptor is not None:
                os.close(descriptor)

    @staticmethod
    def _command_result(result, observed_code=None):
        if isinstance(result, CommandResult):
            return result
        stdout, stderr = _redact(result.stdout), _redact(result.stderr)
        if result.state is ProcessState.EXITED and result.exit_code == 0:
            return CommandResult.success(stdout=stdout, stderr=stderr)
        state_codes = {
            ProcessState.NOT_FOUND: AuthFailureCode.CLI_NOT_FOUND,
            ProcessState.PERMISSION_DENIED: AuthFailureCode.ENVIRONMENT_BLOCKED,
            ProcessState.INVALID_ARGUMENT: AuthFailureCode.UNSAFE_ARGUMENT,
            ProcessState.TIMED_OUT: AuthFailureCode.NETWORK_FAILURE,
        }
        code = state_codes.get(result.state)
        if code is None and result.state is ProcessState.EXITED:
            normalized = (result.stdout + "\n" + result.stderr).lower()
            found = {candidate for candidate, markers in _MARKERS.items()
                     if any(marker in normalized for marker in markers)}
            if _UNAUTHORIZED.search(normalized):
                found.add(AuthFailureCode.TOKEN_REJECTED)
            if _contains_keychain_denial(normalized):
                found.add(AuthFailureCode.KEYCHAIN_PERMISSION_DENIED)
            if _contains_local_io_denial(normalized):
                found.add(AuthFailureCode.ENVIRONMENT_BLOCKED)
            code = observed_code or next((candidate for candidate in _PRECEDENCE if candidate in found), AuthFailureCode.COMMAND_FAILED)
        code = code or AuthFailureCode.COMMAND_FAILED
        message = (_MESSAGES[AuthFailureCode.NETWORK_FAILURE] if result.state is ProcessState.TIMED_OUT
                   else _MESSAGES.get(code, _MESSAGES[AuthFailureCode.COMMAND_FAILED]))
        return CommandResult.failure(code, message, exit_code=normalize_exit_code(result.exit_code), stdout=stdout, stderr=stderr)

    def validate_access_token(self, account: Account) -> AuthResult:
        result = self.execute_authenticated(
            account,
            self._profile_arguments(["projects", "list"], "supabase"),
            timeout_seconds=self.validation_timeout_seconds,
        )
        if result.ok:
            return AuthResult.success("Account authenticated by the Supabase API.")
        return AuthResult.failure(result.code, result.message, exit_code=result.exit_code)

    def login_with_access_token(self, account: Account, supabase_home=None, profile="supabase") -> AuthResult:
        if profile != "supabase":
            return self._native_profile_failure()
        return self._native_auth_result(self._execute_native(account, ["login"], supabase_home, profile),
                                         AuthFailureCode.NATIVE_LOGIN_FAILED, "Native session authenticated.")

    def verify_persisted_session(self, supabase_home=None, profile="supabase") -> AuthResult:
        if profile != "supabase":
            return self._native_profile_failure()
        return self._native_auth_result(self._execute_without_access_token(["projects", "list"], supabase_home, profile),
                                         AuthFailureCode.NATIVE_VERIFICATION_FAILED, "Native session verified.")

    def logout_session(self, supabase_home=None, profile="supabase") -> AuthResult:
        if profile != "supabase":
            return self._native_profile_failure()
        return self._native_auth_result(self._execute_without_access_token(["logout", "--yes"], supabase_home, profile),
                                         AuthFailureCode.NATIVE_LOGOUT_FAILED, "Native session ended.")

    @staticmethod
    def _native_auth_result(result, fallback_code, success_message):
        if result.ok:
            return AuthResult.success(success_message)
        code = fallback_code if result.code is AuthFailureCode.COMMAND_FAILED else result.code
        message = _MESSAGES[fallback_code] if code is fallback_code else result.message
        return AuthResult.failure(code, message, exit_code=result.exit_code)

    @staticmethod
    def _native_profile_failure():
        return AuthResult.failure(
            AuthFailureCode.PROFILE_MISMATCH,
            _MESSAGES[AuthFailureCode.PROFILE_MISMATCH],
        )

    def _native_environment(self, supabase_home):
        env = self._base_environment.copy()
        env.pop("SUPABASE_ACCESS_TOKEN", None)
        env.pop("SUPABASE_PROFILE", None)
        env["SUPABASE_TELEMETRY_DISABLED"] = "1"
        env["DO_NOT_TRACK"] = "1"
        if supabase_home is not None:
            env["SUPABASE_HOME"] = str(supabase_home)
        return env

    def _profile_arguments(self, arguments, profile):
        return [*arguments, "--profile", profile]

    def _execute_native(self, account, arguments, supabase_home, profile):
        if profile != "supabase":
            return self._native_profile_failure()
        argv, env, failure = self._prepare_authenticated_invocation(
            account, self._profile_arguments(arguments, profile)
        )
        if failure is not None:
            return failure
        if supabase_home is not None:
            env["SUPABASE_HOME"] = str(supabase_home)
        return self._run(argv, env, timeout_seconds=self.validation_timeout_seconds)

    def _execute_without_access_token(self, arguments, supabase_home=None, profile=None):
        if profile != "supabase":
            return self._native_profile_failure()
        env = self._native_environment(supabase_home)
        return self._run(self._profile_arguments(arguments, profile), env, timeout_seconds=self.validation_timeout_seconds)

    def _prepare_authenticated_invocation(self, account, arguments):
        command_arguments = [str(argument) for argument in arguments]
        if not command_arguments:
            return None, None, CommandResult.failure(AuthFailureCode.COMMAND_EMPTY, "Provide a Supabase CLI command to run.")
        if _contains_sensitive_argument(command_arguments):
            return None, None, CommandResult.failure(AuthFailureCode.UNSAFE_ARGUMENT, "Arguments carrying a token are not allowed.")
        if not account.token:
            return None, None, CommandResult.failure(AuthFailureCode.TOKEN_MISSING, "Access token not found.")
        if not account.validate_token():
            return None, None, CommandResult.failure(AuthFailureCode.TOKEN_FORMAT_INVALID, "The stored token uses an invalid format.")
        env = self._native_environment(None)
        env["SUPABASE_ACCESS_TOKEN"] = account.token
        return command_arguments, env, None

    def execute_authenticated(self, account: Account, arguments: Sequence[str], timeout_seconds: Optional[float] = None) -> CommandResult:
        return self._execute_authenticated_engine(account, arguments, lambda _chunk: None, lambda _chunk: None,
                                                  STREAM_SAMPLE_LIMIT, timeout_seconds)

    def execute_authenticated_streaming(self, account: Account, arguments: Sequence[str], stdout_sink: OutputSink,
                                        stderr_sink: OutputSink, sample_limit: int = STREAM_SAMPLE_LIMIT) -> CommandResult:
        return self._execute_authenticated_engine(account, arguments, stdout_sink, stderr_sink, sample_limit, None)

    def execute_account_scoped_streaming(self, account: Account, arguments: Sequence[str], stdout_sink: OutputSink,
                                         stderr_sink: OutputSink, sample_limit: int = STREAM_SAMPLE_LIMIT) -> CommandResult:
        argv, env, failure = self._prepare_account_scoped_invocation(account, arguments)
        if failure is not None:
            return failure
        return self._run(argv, env, stdout_sink, stderr_sink, sample_limit, None)

    def _prepare_account_scoped_invocation(self, account, arguments):
        command_arguments = [str(argument) for argument in arguments]
        if not command_arguments:
            return None, None, CommandResult.failure(
                AuthFailureCode.COMMAND_EMPTY,
                "Provide a Supabase CLI command to run.",
            )
        subcommand, unknown_flag = _scoped_invocation(command_arguments)
        if _contains_profile_override(command_arguments):
            return None, None, CommandResult.failure(
                AuthFailureCode.PROFILE_MISMATCH,
                _MESSAGES[AuthFailureCode.PROFILE_MISMATCH],
            )
        if unknown_flag is not None:
            return None, None, CommandResult.failure(
                AuthFailureCode.UNSAFE_ARGUMENT, _SCOPED_UNKNOWN_FLAG_MESSAGE
            )
        if subcommand in _SCOPED_BLOCKED_COMMANDS:
            return None, None, CommandResult.failure(
                AuthFailureCode.UNSAFE_ARGUMENT, _SCOPED_SESSION_COMMAND_MESSAGE
            )
        return self._prepare_authenticated_invocation(
            account, _pinned_scoped_arguments(command_arguments)
        )

    def _execute_authenticated_engine(self, account, arguments, stdout_sink, stderr_sink, sample_limit, timeout_seconds):
        argv, env, failure = self._prepare_authenticated_invocation(account, arguments)
        if failure is not None:
            return failure
        return self._run(argv, env, stdout_sink, stderr_sink, sample_limit, timeout_seconds)

    def _version_command(self) -> CommandResult:
        env = self._native_environment(None)
        return self._run(["--version"], env, timeout_seconds=self.validation_timeout_seconds)

    def inspect_compatibility(self) -> SupabaseCLICompatibility:
        result = self._version_command()
        if not result.ok:
            state = (
                SupabaseCLICompatibilityState.MISSING
                if result.code is AuthFailureCode.CLI_NOT_FOUND
                else SupabaseCLICompatibilityState.BLOCKED
            )
            return SupabaseCLICompatibility(
                state=state,
                minimum_version=MINIMUM_VERSION_TEXT,
                version=None,
                result=AuthResult.failure(
                    result.code, result.message, exit_code=result.exit_code
                ),
            )

        parsed = _parse_version(result.stdout, result.stderr)
        version = ".".join(str(part) for part in parsed[:3]) if parsed else None
        if parsed is None or parsed < MINIMUM_VERSION:
            compatibility = AuthResult.failure(
                AuthFailureCode.CLI_INCOMPATIBLE,
                "The installed Supabase CLI version is incompatible.",
            )
            return SupabaseCLICompatibility(
                state=SupabaseCLICompatibilityState.INCOMPATIBLE,
                minimum_version=MINIMUM_VERSION_TEXT,
                version=version,
                result=compatibility,
            )
        return SupabaseCLICompatibility(
            state=SupabaseCLICompatibilityState.COMPATIBLE,
            minimum_version=MINIMUM_VERSION_TEXT,
            version=version,
            result=AuthResult.success("Supabase CLI is compatible."),
        )

    def preflight(self) -> AuthResult:
        return self.inspect_compatibility().result
