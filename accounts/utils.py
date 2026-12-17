from .models import ApprovalLog, Notification


def notify(user, message, link=""):
    Notification.objects.create(user=user, message=message[:255], link=link)


def log_action(actor, action, target_type, target_id, label, note=""):
    ApprovalLog.objects.create(
        actor=actor, action=action, target_type=target_type,
        target_id=target_id, target_label=label[:255], note=note,
    )
