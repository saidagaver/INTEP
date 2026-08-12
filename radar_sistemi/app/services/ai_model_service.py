"""
app/services/ai_model_service.py — v5.2 (VOLUME I §8.10, VOLUME III —
Separation of Duties): AI Model Registry + Lifecycle.

Lifecycle: REGISTERED -> TESTING -> EVALUATED -> APPROVED -> PILOT ->
STAGING -> PRODUCTION -> MONITORING -> RETIRED.

**Separation of Duties (maker-checker)**: the person who REGISTERS a
model (AI Administrator) CANNOT APPROVE it (deploy it to production) — this
is a DIRECT application of the principle emphasized in VOLUME III
(eliminating the risk of accidentally or deliberately deploying one's own
model to production "by oneself").
"""
from ..exceptions import AppException
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class SelfApprovalNotAllowedException(AppException):
    default_error_code = "SELF_APPROVAL_NOT_ALLOWED"
    default_http_status = 409

    def __init__(self):
        super().__init__("The user who registered the model cannot approve it (Separation of Duties)")


class AIModelService:
    def __init__(self, ai_model_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.ai_model_repository = ai_model_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_AI_MODELS")
    def register(self, actor_username: str, name: str, version: str, category: str,
                 notes: str = "") -> int:
        model_id = self.ai_model_repository.register(name, version, category, actor_username, notes)
        self.audit_service.log(actor_username, "ai_model_registered", f"{name} v{version} ({category})")
        return model_id

    @require_permission("CAN_MANAGE_AI_MODELS")
    def mark_tested(self, actor_username: str, model_id: int) -> None:
        self.ai_model_repository.set_status(model_id, "TESTING")
        self.audit_service.log(actor_username, "ai_model_status", f"model_id={model_id} -> TESTING")

    @require_permission("CAN_MANAGE_AI_MODELS")
    def mark_evaluated(self, actor_username: str, model_id: int) -> None:
        self.ai_model_repository.set_status(model_id, "EVALUATED")
        self.audit_service.log(actor_username, "ai_model_status", f"model_id={model_id} -> EVALUATED")

    @require_permission("CAN_APPROVE_AI_MODEL")
    def approve(self, actor_username: str, model_id: int) -> None:
        model = self.ai_model_repository.get_by_id(model_id)
        if model.registered_by == actor_username:
            raise SelfApprovalNotAllowedException()
        self.ai_model_repository.record_approval(model_id, actor_username)
        self.audit_service.log(actor_username, "ai_model_approved", f"model_id={model_id}")

    @require_permission("CAN_APPROVE_AI_MODEL")
    def deploy_to_production(self, actor_username: str, model_id: int) -> None:
        model = self.ai_model_repository.get_by_id(model_id)
        if model.status != "APPROVED":
            raise AppException(f"Model must be in 'APPROVED' status (currently: {model.status})",
                                error_code="INVALID_MODEL_STATUS")
        self.ai_model_repository.record_deployment(model_id)
        self.audit_service.log(actor_username, "ai_model_deployed", f"model_id={model_id}")

    @require_permission("CAN_MANAGE_AI_MODELS")
    def retire(self, actor_username: str, model_id: int, reason: str) -> None:
        self.ai_model_repository.record_retirement(model_id)
        self.audit_service.log(actor_username, "ai_model_retired", f"model_id={model_id}: {reason}")

    def get_production_model(self, category: str):
        return self.ai_model_repository.get_production_model_for_category(category)
