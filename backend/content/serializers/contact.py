from rest_framework import serializers
from content.models import Contact

class ContactSerializer(serializers.ModelSerializer):
    """
    Serializer for the Contact model.
    """
    # Optional in the contact forms. The column does not accept null, so a
    # contact without a phone number keeps an empty one.
    phone_number = serializers.CharField(
        max_length=20, required=False, allow_blank=True, allow_null=True,
    )

    class Meta:
        model = Contact
        fields = '__all__'

    def validate_phone_number(self, value):
        return value or ''
