from .models import AuditLog, HealthRecordAccessLog


def log_audit_event(
    *,
    actor,
    action: str,
    target_type: str,
    target_id: str = "",
    metadata: dict | None = None,
    ip_address: str | None = None,
    institution_id: str = "campus-main",
) -> AuditLog:
    """Record an immutable privileged/administrative audit event."""
    return AuditLog.objects.create(
        institution_id=getattr(actor, "institution_id", institution_id) if actor else institution_id,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        actor_role=getattr(actor, "role", "") if actor else "",
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata or {},
        ip_address=ip_address,
    )


def log_health_record_access(
    *,
    actor,
    visit_record_id,
    patient_id,
    access_type: str = HealthRecordAccessLog.AccessType.READ,
    reason: str = "",
    ip_address: str | None = None,
    institution_id: str = "campus-main",
) -> HealthRecordAccessLog:
    """Record an immutable audit event for every health-record read or mutation."""
    return HealthRecordAccessLog.objects.create(
        institution_id=getattr(actor, "institution_id", institution_id) if actor else institution_id,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        actor_role=getattr(actor, "role", "") if actor else "",
        visit_record_id=visit_record_id,
        patient_id=patient_id,
        access_type=access_type,
        reason=reason[:160],
        ip_address=ip_address,
    )
