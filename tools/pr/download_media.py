from model.element import DownloadMediaArgs
from service.element import download_media

NAME = "premiere_download_media"
DESCRIPTION = (
    "传入 URL 和可能的类型 image 或 video。自动尝试下载，返回分类和缓存路径。"
    "网站要求登录时会创建登录请求，也可用 request_cookies: true 发起。"
    "YouTube 需要登录时会尝试使用用户已保存的凭据。若仍需登录，请让用户在本机前端「工作间 → 下载登录」打开 YouTube 登录。"
    "其他网站可在同一界面提交该站点的 cookies.txt，切勿在聊天中索取 Cookie。"
    "用返回的 request_id 查询状态和下载结果。"
)
INPUT_MODEL = DownloadMediaArgs
execute = download_media
