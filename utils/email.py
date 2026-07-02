import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.core.config import get_smtp_config
from utils.logging_config import crud_logger

def send_otp_email(to_email: str, name: str, otp: str):
  """
  * Mengirim email OTP verifikasi pendaftaran menggunakan SMTP.
  * Fungsi ini aman dijalankan di background thread (FastAPI BackgroundTasks).
  """
  config = get_smtp_config()
  if not config["user"] or not config["password"]:
    crud_logger.warning(
      "SMTP_USER atau SMTP_PASSWORD belum dikonfigurasi. Pengiriman email ke %s dilewati. OTP: %s",
      to_email,
      otp,
    )
    return

  msg = MIMEMultipart()
  msg["From"] = config["sender"]
  msg["To"] = to_email
  msg["Subject"] = f"{otp} adalah Kode Verifikasi RAG Study App Anda"

  html_content = f"""
  <!DOCTYPE html>
  <html>
  <head>
    <meta charset="utf-8">
    <title>Verifikasi OTP</title>
  </head>
  <body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; background-color: #F8FAFC; margin: 0; padding: 40px 20px; color: #0F172A;">
    <div style="max-width: 500px; margin: 0 auto; background-color: #ffffff; border-radius: 20px; box-shadow: 0 10px 30px rgba(15, 23, 42, 0.05); padding: 40px; border: 1px solid #E2E8F0;">
      <!-- Logo / Header -->
      <div style="text-align: center; margin-bottom: 30px;">
        <h2 style="font-size: 24px; font-weight: 800; color: #4F46E5; margin: 0; letter-spacing: -0.5px;">RAG Study App</h2>
        <div style="height: 3px; width: 40px; background-color: #4F46E5; margin: 10px auto 0 auto; border-radius: 2px;"></div>
      </div>
      
      <!-- Body Text -->
      <p style="font-size: 16px; line-height: 1.6; color: #334155; margin-bottom: 20px;">
        Halo <strong>{name}</strong>,
      </p>
      <p style="font-size: 15px; line-height: 1.6; color: #475569; margin-bottom: 30px;">
        Terima kasih telah mendaftar di RAG Study App! Silakan masukkan kode OTP di bawah ini ke aplikasi Anda untuk memverifikasi alamat email dan mengaktifkan akun Anda.
      </p>
      
      <!-- OTP Box -->
      <div style="text-align: center; margin-bottom: 35px;">
        <div style="background-color: #F1F5F9; border: 1px dashed #CBD5E1; padding: 20px 40px; font-size: 32px; font-weight: 800; letter-spacing: 8px; color: #4F46E5; display: inline-block; border-radius: 16px;">
          {otp}
        </div>
      </div>
      
      <!-- Info Footer -->
      <div style="border-top: 1px solid #E2E8F0; padding-top: 25px; text-align: center;">
        <p style="font-size: 13px; line-height: 1.5; color: #94A3B8; margin: 0;">
          Kode OTP ini hanya berlaku selama <strong>5 menit</strong>.<br>
          Jika Anda tidak merasa melakukan pendaftaran ini, silakan abaikan email ini.
        </p>
      </div>
    </div>
  </body>
  </html>
  """
  msg.attach(MIMEText(html_content, "html"))

  try:
    crud_logger.info("Memulai koneksi SMTP ke %s:%s...", config["host"], config["port"])
    with smtplib.SMTP(config["host"], config["port"]) as server:
      server.starttls()
      server.login(config["user"], config["password"])
      server.sendmail(config["sender"], to_email, msg.as_string())
    crud_logger.info("Email verifikasi OTP berhasil dikirim ke %s", to_email)
  except Exception as e:
    crud_logger.error("Gagal mengirim email OTP ke %s: %s", to_email, str(e))
