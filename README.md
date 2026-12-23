# TVBox 直播订阅

[查看最近一次刷新](https://github.com/B0T-stan/tvbox-live/actions/workflows/tv.yml) · [查看已发布文件](https://github.com/B0T-stan/tvbox-live/tree/tv-output)

## 中国大陆网络使用建议

| 情况 | 建议填入 TVBox 直播设置的地址 |
| --- | --- |
| 列表加载慢，只看央视和卫视 | https://tv.466665.xyz/lite.txt |
| 频道播放卡顿，优先试双分片检测版 | https://tv.466665.xyz/smooth.txt |
| GitHub Pages 打不开，使用 CDN 备用入口 | https://cdn.jsdelivr.net/gh/B0T-stan/tvbox-live@tv-output/smooth.txt |
| 保留台标和 XMLTV | https://tv.466665.xyz/smooth.m3u |
| 只看测到的大陆 IP 线路，缺台较多 | https://tv.466665.xyz/cn.txt |
| 中国移动 IPv6 环境试用，首条含未实测的候选 | https://tv.466665.xyz/mobile6-test.txt |

TXT 通过 # 合并同一频道的多条线路。播放器不自动切换时可手动换线。备用 CDN 可能缓存旧版本，只提供订阅文件，视频仍由原站直接提供。分版无可用线路时不生成。所有地址的可用性均受地区和运营商影响。

主清单会优先选择两个不同分片下载有余量的线路，再优先考虑入口与媒体分片 IP 均匹配 17mon 中国 IPv4 地址段的线路。双分片版要求慢的一次下载速率达到两段中较高平均码率的 1.25 倍，且清单加载在 5 秒内。参考数据来自 GitHub 执行机，不能代表家庭网络。除 sources.txt 外，还会检查 live.zhi35.com、live.zbds.top 和 zbefine/iptv 的公开列表。

## 电视端

在 TVBox 的直播设置填入下列完整地址。首次构建成功后可用。

| 选择 | 地址 |
| --- | --- |
| 多线路与台标 | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/live.m3u |
| 同频道合并线路 | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/live.txt |
| 每台只保留首选 | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/best.m3u |
| 720p 及以上 | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/hd.m3u |
| 节目单 XMLTV | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/epg.xml |
| 频道数和测速记录 | https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output/status.json |

如果客户端将同名多线路显示成多个频道，优先试 live.txt。tvbox.json 只含直播，切换配置接口前应备份原设置。部分客户端需要手动填写 XMLTV 地址。IPv4 与 IPv6 清单仅在有通过检测的对应线路时生成，域名最终解析取决于电视网络。

## 运行与维护

- 每天北京时间 02:17 触发，GitHub Actions 可能延后执行。手动刷新可在 Actions → TVBox → Run workflow 中选择 main。公开仓库长期无活动时请注意 GitHub 的定时任务停用通知。
- 每次从 sources.txt 读取公开 M3U，去重后检测 HLS 和媒体片段。相同主机并发最多两个，连续失败或达到时间上限将跳过剩余检测。按分辨率、样本下载速度、响应时间排序，每台最多四个不同主机。4K 和 8K 可以是频道名称，实测高度见 status.json。
- 先生成文件，再发布至独立的 tv-output 分支。少于 10 个频道、节目单完全缺失或台标全部失败将阻止新版本发布。不要在输出分支手动保存其他文件。
- 节目资料来自 epg.112114.xyz、epg.pw 与 live.fanmingming.com，限名称可匹配的频道。台标来自上述站点和原始清单。节目时间、频道内容与线路质量可能变化，GitHub 机房测速无法代表所有地区和运营商。
- 不转播视频。终端直接请求第三方直播地址。请仅在有权收看的地区使用并遵守各来源条款。请勿把私有订阅、个人令牌或账号写入公开仓库。

## 可选的专用域名

在 Settings → Pages 将 Source 设为 GitHub Actions，添加自定义域名 tv.466665.xyz。Cloudflare 的 tv 记录应为 CNAME，指向 b0t-stan.github.io，仅 DNS。请先核对现有记录，避免覆盖其他服务。证书签发后开启 Enforce HTTPS，再手动刷新。域名生效后可使用 https://tv.466665.xyz/live.m3u 。GitHub 备用地址独立保留。
