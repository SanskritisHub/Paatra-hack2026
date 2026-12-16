from pydantic import BaseModel, Field, SecretStr


class Login(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_-]{3,48}$")
    password: SecretStr = Field(min_length=12, max_length=128)


class Register(Login):
    workspace: str = Field(min_length=1, max_length=80)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
