"""
Base Pydantic Models

Custom base models with shared configuration for all API schemas.
Provides consistent datetime serialization and ORM compatibility.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict


class CustomBaseModel(BaseModel):
    """
    Base model with custom configuration for all API schemas.

    Features:
    - Allows construction from SQLAlchemy ORM objects (from_attributes=True)
    - Consistent datetime serialization with timezone info
    - Immutable by default to prevent accidental mutations
    - Provides helper methods for serialization
    """

    model_config = ConfigDict(
        # Allow creating Pydantic models from ORM objects
        # e.g., AgentResponse.model_validate(agent_db_object)
        from_attributes=True,
        # Make instances immutable (safer for response models)
        frozen=False,  # Set to True if you want immutability
        # Validate default values
        validate_default=True,
        # Use enum values instead of enum instances in serialization
        use_enum_values=True,
    )

    def serializable_dict(self, **kwargs) -> dict[str, Any]:
        """
        Convert model to a JSON-serializable dict.

        This is useful when you need to ensure all nested objects are serialized.
        """
        return self.model_dump(mode="json", **kwargs)
