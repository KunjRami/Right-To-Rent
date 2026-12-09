from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)
    role: str = "tenant"
    phone: str = ""

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class PropertyIn(BaseModel):
    title: str = Field(min_length=5, max_length=140)
    description: str = ""
    propertyType: str = "Apartment"
    bedrooms: int = Field(ge=0, le=12)
    bathrooms: int = Field(ge=0, le=12)
    areaSqFt: int = Field(ge=0, le=100000)
    rent: int = Field(gt=0)
    deposit: int = Field(ge=0)
    furnishing: str = "Unfurnished"
    amenities: List[str] = []
    images: List[str] = []
    locality: str
    city: str
    state: str = "Gujarat"
    latitude: float
    longitude: float
    availableFrom: str = "Available now"

class EnquiryIn(BaseModel):
    propertyId: str
    message: str = Field(min_length=5, max_length=1000)
