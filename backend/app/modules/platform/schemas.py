from pydantic import BaseModel


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str
