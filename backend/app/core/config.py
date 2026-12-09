from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    mongodb_uri: str = "mongodb+srv://kunjrami106_db_user:7tZxPtqzjxdZK5eT@righttorent-cluster.l6kwktz.mongodb.net/"
    database_name: str = "righttorent"
    jwt_secret: str = "Kunj@2005"
    jwt_exp_minutes: int = 1440
    frontend_origin: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
