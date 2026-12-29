from rest_framework import serializers


class StrictFieldsMixin:

    forbid_id_field: bool = True

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError(
                {"non_field_errors": ["El cuerpo de la petición debe ser un objeto JSON válido."]}
            )

        errors = {}

        if self.forbid_id_field and "id" in data:
            errors["id"] = [
                "No está permitido enviar ni sobrescribir el campo 'id'. "
                "El identificador es gestionado automáticamente por MySQL."
            ]

        writable_fields = {
            name
            for name, field in self.fields.items()
            if not field.read_only
        }
        unknown_fields = sorted(set(data.keys()) - writable_fields - ({"id"} if self.forbid_id_field else set()))
        if unknown_fields:
            errors["campos_no_permitidos"] = [
                f"Se recibieron campos desconocidos no permitidos: {', '.join(unknown_fields)}."
            ]

        if errors:
            raise serializers.ValidationError(errors)

        return super().to_internal_value(data)
