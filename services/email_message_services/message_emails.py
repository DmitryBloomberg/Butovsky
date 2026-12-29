import os
from pathlib import Path
import resend
from dotenv import load_dotenv

# Явно указываем путь к файлу рядом со скриптом
env_path = Path(__file__).parent / "api.env"
load_dotenv(dotenv_path=env_path)

resend.api_key = os.environ["RESEND_API_KEY"]

r = resend.Emails.send({
    "from": "onboarding@resend.dev",
    "to": "dimonvip486@gmail.com",
    "subject": "Hello World",
    "html": "<p>Congrats on sending your <strong>first email</strong>!</p>"
})

print(r)