from django.db.models import Avg, Count, FloatField, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce


def rating_annotations(field, outer="pk"):
    """avg_rating / review_count for `hospital` or `doctor`, ignoring hidden reviews.

    Subqueries are used (instead of joins) so counts are never inflated by other joins.
    """
    from .models import Review

    base = (
        Review.objects.filter(**{field: OuterRef(outer)}, is_hidden=False)
        .order_by()
        .values(field)
        .annotate(a=Avg("rating"), c=Count("pk"))
    )
    return {
        "avg_rating": Subquery(base.values("a")[:1], output_field=FloatField()),
        "review_count": Coalesce(Subquery(base.values("c")[:1], output_field=IntegerField()), 0),
    }
