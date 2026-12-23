from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from rest_framework.response import Response
from rest_framework import status
from content.serializers.contact import ContactSerializer
from rest_framework.decorators import api_view
from content.services import contact_limits
from content.utils import now_bogota, send_email_notification


def _send_unmailed_notice(contact):
    """Tell the team that messages are being saved without an email of their own."""
    inbox = f"{settings.FRONTEND_BASE_URL.rstrip('/')}{reverse('admin:content_contact_changelist')}"
    until = (now_bogota() + timedelta(seconds=contact_limits.WINDOW_SECONDS)).strftime('%H:%M')
    send_email_notification(
        'Contacto: hay mensajes nuevos que se guardan sin correo',
        f"""
En la última hora llegaron más de {contact_limits.EMAILS_PER_HOUR} mensajes por el formulario de contacto.

Desde el de {contact.email} ({contact.subject}), los nuevos se guardan sin mandar un correo por cada uno.
Están todos en esta lista, del más nuevo al más viejo:
{inbox}

Hasta las {until} (hora de Bogotá) pueden seguir llegando mensajes sin correo.
Conviene mirar la lista otra vez después de esa hora.
        """,
    )


@transaction.non_atomic_requests
@api_view(['POST'])
def new_contact(request):
    """
    API view to create a new Contact message.

    A visitor over the hourly limit is asked to wait. When the whole form is over
    its own, the message is saved and only its email is held (see contact_limits).

    Outside the request transaction: the message is stored, and the counters are
    free for other visitors, before its email leaves.
    """
    serializer = ContactSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        wait = contact_limits.visitor_wait(request)
        if wait:
            return Response(
                {'code': 'contact_limit', 'detail': 'Too many messages from this address.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(wait)},
            )

        contact = serializer.save()

        if not contact_limits.take_email():
            if contact_limits.take_notice():
                _send_unmailed_notice(contact)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        # Prepare data for email notification
        email = contact.email
        phone = contact.phone_number or 'No proporcionado'
        subject = contact.subject
        message = contact.message
        budget = contact.budget or 'No especificado'
        
        # Create email subject and body
        email_subject = f"Nuevo mensaje de contacto: {subject}"
        email_body = f"""
Nuevo mensaje de contacto recibido:

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📧 Email: {email}
📱 Teléfono: {phone}
💰 Presupuesto: {budget}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📝 Asunto: {subject}

💬 Mensaje:
{message}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Este mensaje fue enviado desde el formulario de contacto de projectapp.co
        """
        
        # Send email notification
        send_email_notification(email_subject, email_body)
        
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
