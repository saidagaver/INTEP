"""
app/integrations/external_system_adapter.py — adapter interface for
integration with government agencies/external systems.

NOTE (honesty): integrating with real government registries requires
REAL credentials/a legal agreement (see the earlier time-estimation
discussion) — these adapters are ONLY an example of "how such an
integration layer SHOULD be structured", they do NOT make a real
connection.
"""
from abc import ABC, abstractmethod
from typing import Optional


class ExternalSystemAdapter(ABC):
    system_name: str = "GENERIC"

    @abstractmethod
    def health_check(self) -> bool:
        ...


class VehicleRegistryAdapter(ExternalSystemAdapter):
    """(Illustrative) integration with the State Vehicle Registry — in a
    real system this would perform an ownership lookup by VIN/plate."""
    system_name = "STATE_VEHICLE_REGISTRY"

    def health_check(self) -> bool:
        return True  # STUB — there is NO real HTTP/SOAP call

    def lookup_owner_by_plate(self, plate: str) -> Optional[dict]:
        return None  # STUB — no data can be returned without a real integration


class ESignatureAdapter(ExternalSystemAdapter):
    """Electronic Signature (Asan Imza-like) integration — for digitally
    signing legal decisions (e.g. supervisor approval) (illustrative)."""
    system_name = "E_SIGNATURE_GATEWAY"

    def health_check(self) -> bool:
        return True

    def sign_document(self, document_hash: str, signer_id: str) -> str:
        raise NotImplementedError("Real e-signature integration is not connected (STUB)")
