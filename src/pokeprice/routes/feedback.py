"""Visitors' opinions: sent from the storefront, read in the management (decision 0060)."""

from fastapi import Depends, HTTPException, Request

from ..feedback import FeedbackFull
from ..schemas import FeedbackCreate
from .context import AppContext


def register_feedback(app, ctx: AppContext):
    """Register the public form's route and the team's."""
    feedback = ctx.feedback
    opinions = ctx.limits.feedback
    client_of = ctx.limits.client_of
    public_rate = ctx.limits.public_rate
    staff = ctx.auth.staff
    editor = ctx.auth.editor

    @app.post("/api/public/feedback", status_code=202)
    def feedback_send(values: FeedbackCreate, request: Request, _=Depends(public_rate)):
        if not opinions.hit(client_of(request)):
            raise HTTPException(429, "Trop d’avis depuis cette adresse. Réessayez plus tard.")
        try:
            feedback.add(values.topic, values.message, values.language)
        except FeedbackFull:
            raise HTTPException(503, "Les avis sont momentanément fermés. Réessayez plus tard.") from None
        return {"ok": True}

    @app.get("/api/feedback")
    def feedback_index(user=Depends(staff)):
        return feedback.listing()

    @app.post("/api/feedback/{feedback_id}/read")
    def feedback_read(feedback_id: str, user=Depends(editor)):
        feedback.mark_read(feedback_id)
        return {"ok": True}

    @app.delete("/api/feedback/{feedback_id}")
    def feedback_delete(feedback_id: str, user=Depends(editor)):
        feedback.delete(feedback_id)
        return {"ok": True}
