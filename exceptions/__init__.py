class PremiereError(Exception):
    def __init__(self, code: str, status: int, message: str, *, details: dict | None = None) -> None:
        """封装可由 HTTP 层返回的 Premiere 操作错误。"""
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details or {}


class WorkspaceProjectNotFound(LookupError):
    pass


class AfterEffectsError(Exception):
    def __init__(self, code: str, status: int, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details or {}
