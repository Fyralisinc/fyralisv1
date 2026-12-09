from dataclasses import dataclass


@dataclass(frozen=True)
class InstallationIdentity:
    tenant_id: str
    installation_id: str
    generation: int

    def __post_init__(self) -> None:
        if not self.tenant_id.strip() or not self.installation_id.strip() or self.generation < 1:
            raise ValueError(
                "An explicit tenant, installation and positive generation are required"
            )
