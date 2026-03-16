from pydantic import BaseModel
from pydantic_settings import BaseSettings
from pydantic_settings import YamlConfigSettingsSource


class BedrockConfig(BaseModel):
    model_id: str
    region: str


class Settings(BaseSettings):
    model_config = {"env_nested_delimiter": "__", "yaml_file": "config/settings.yml"}

    bedrock_model: BedrockConfig
    google_chat_summary_channel: str
    gchat_token_path: str = "token.json"
    gchat_thread_lookback_hours: int = 48

    @classmethod
    def settings_customise_sources(cls, settings_cls, **kwargs):
        return (
            kwargs["env_settings"],
            YamlConfigSettingsSource(settings_cls),
            kwargs["dotenv_settings"],
            kwargs["init_settings"],
        )


settings = Settings()
