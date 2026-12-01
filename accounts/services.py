from django.db import transaction

from audit.services import log_audit_event
from .models import User, UserProfile, UserRole


@transaction.atomic
def create_user_with_profile(
    *,
    username: str,
    password: str,
    email: str = "",
    first_name: str = "",
    last_name: str = "",
    role: str = UserRole.STUDENT_STAFF,
    phone: str = "",
    campus_id_number: str = "",
    department_or_hostel: str = "",
    institution_id: str = "campus-main",
    actor: User | None = None,
) -> User:
    """Create a user and associated profile atomically, recording an audit event if created by an admin."""
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        role=role,
        phone=phone,
        institution_id=institution_id,
    )
    UserProfile.objects.create(
        user=user,
        institution_id=institution_id,
        campus_id_number=campus_id_number,
        department_or_hostel=department_or_hostel,
    )
    if actor is not None:
        log_audit_event(
            actor=actor,
            action="USER_CREATED",
            target_type="User",
            target_id=str(user.id),
            metadata={"role": role},
            institution_id=institution_id,
        )
    return user


@transaction.atomic
def update_user_role(*, target_user: User, new_role: str, actor: User) -> User:
    """Change a user's role with audit trail."""
    old_role = target_user.role
    target_user.role = new_role
    target_user.save(update_fields=["role", "updated_at"])
    log_audit_event(
        actor=actor,
        action="USER_ROLE_UPDATED",
        target_type="User",
        target_id=str(target_user.id),
        metadata={"old_role": old_role, "new_role": new_role},
        institution_id=target_user.institution_id,
    )
    return target_user
