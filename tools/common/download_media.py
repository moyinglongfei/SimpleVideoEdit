from model.pr_element import DownloadMediaArgs
from service.element import download_media

NAME = "download_media"
DESCRIPTION = (
    "按 URL 自动下载图片或视频到缓存。需登录时会创建请求（或传 request_cookies=true）："
    "YouTube 优先用已存凭据，否则请引导用户到本机前端「工作间 → 下载登录」登录，其他站点在同一界面提交 cookies.txt，切勿在聊天中索取 Cookie；"
    "用 request_id 查询进度。"
)
INPUT_MODEL = DownloadMediaArgs
execute = download_media
