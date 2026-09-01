class FyralisError(Exception):
    """Base for typed application failures."""


class ContractConflict(FyralisError):
    pass


class StaleSnapshot(FyralisError):
    pass
