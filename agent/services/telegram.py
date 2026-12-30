from services.base import AppService


class TelegramService(AppService):
    name = "Telegram"
    package_id = "Telegram.TelegramDesktop"
    server_package = "telegram"  # server/packages/telegram/tsetup-x64.*.exe
    # Telegram's tsetup is an Inno Setup installer
    silent_args = ["/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/SP-"]
