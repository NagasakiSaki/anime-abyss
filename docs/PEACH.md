# Anime Abyss · 蜜桃海岸

## 页面与交互

- 首页插画区域支持点按。海浪由三条 SVG 路径分别摆动，WebGL 着色器根据球面法线计算气泡的边缘反光和高光。页面切到后台或插画滚出视口时停止绘制。设备不支持 WebGL 时仍会显示完整插画。
- 人气放映厅按原有的受众广度排序取前 12 部。拖动海报、按方向键或点圆点即可切换。拖动结束后，按松手速度推算目标，再用临界阻尼弹簧吸附。每张海报只有一个 DOM 节点，避免重复的表单、焦点和对比项。
- 平铺选择在当前标签页保留。少于 10 部作品或不支持指针事件时直接显示网格。停用 JavaScript 后仍可通过链接查看作品。
- 首页、发现页和偏好推荐页的海报支持电影票速览。鼠标悬停或键盘聚焦可看到速览按钮，触屏上可直接点海报右下角。使用方向键或横滑可翻页，Esc 关闭。简介由服务端去掉 HTML 标签、截短并转义，浏览器通过 textContent 写入。
- 支持跨文档 View Transitions 的浏览器可以在海报和作品详情页间衔接封面。普通链接保留原有的打开方式。顶部暂停键保存在本机，首次访问时按系统减少动态效果偏好初始化。
- 前端使用项目原有的 Jinja、Tabler、Lucide 和 ECharts。新增的脚本与字体随项目提供，无需 Node 构建步骤。原有数据库、评分和推荐算法沿用上一版。

## 配色与参考

| 色彩 | 色值 | 页面用途 |
| --- | --- | --- |
| 奶油黄 | `#FEECAA` | 随机佳作、浪花、分层 |
| 蜜桃粉 | `#FDC0C5` | 主操作、进度和强调色 |
| 焦糖棕 | `#AF7351` | 轮廓、票面装饰 |
| 浅蓝 | `#D2EEF2` | 海面、动效开关和数据卡 |
| 奶油底色 | `#FFFAF0` | 页面底色 |
| 深棕 | `#553628` | 正文及图标 |

四个主色来自用户提供的「蜜桃乳酪糕」色卡。正文和图表标签采用深色以增强对比度。

[CSS Design Awards 上的 Table Tales](https://www.cssdesignawards.com/sites/table-tales/50552/) 提供了插画与交互结合的设计参考。[Codrops 环形画廊](https://tympanus.net/codrops/2021/02/23/creating-an-infinite-circular-gallery-using-webgl-with-ogl-and-glsl-shaders/) 启发了连续滚动和弧形编排。本站由原生 JS 和 CSS 3D 投影海报，WebGL 负责首页气泡。

## 素材和许可

- [首页插画](../abyss/static/img/peach-coast.webp) 使用 OpenAI 图像生成工具创作，单独压缩为 WebP。文字、按钮、海浪和气泡均由页面独立渲染。鲸鱼标志和缺图占位为手绘 SVG。
- 英文字标与数字使用 [Fredoka](https://github.com/google/fonts/tree/main/ofl/fredoka) 的 650 字重子集。中文展示字使用 [站酷快乐体](https://github.com/google/fonts/tree/main/ofl/zcoolkuaile) 子集。派生字体已重命名。许可见 [Fredoka OFL](../abyss/static/vendor/Fredoka-OFL.txt) 和 [ZCOOL OFL](../abyss/static/vendor/ZCOOL-OFL.txt)。正文使用系统字体。
- 动画海报仍由项目的 Bangumi 封面服务提供。缺图或离线缓存未命中时会显示本地占位图。

<details>
<summary>首页插画生成提示词</summary>

```text
Use case: illustration-story. Ultra-wide horizontal 3:1 full bleed key art for an original whimsical high-end Japanese anime website, absolutely no words. Premium hand-drawn cel anime illustration with the fresh air of a summer soda ad and exquisite textured background painting. On the RIGHT side only, a joyful young adult woman with fluffy short peach-pink bob hair blowing to the left, flyaway strands, golden star hairpins, warm caramel sparkling eyes, large cute over-ear cream retro headphones with a tiny yellow shooting-star motif, an oversized ivory hoodie with pastel pink accents and a pale blue collar. Seen from chest up and turned three-quarter towards the viewer, she laughs with an open smile and leans her cheek against a friendly small plump sky-blue baby whale floating beside her. The tiny whale has shiny dark round eyes, cream belly, tiny spout, blush and a rounded tail. The woman is looking at the viewer. A few floating 4-point golden sparkles and iridescent soap bubbles. Peach clouds drift over a turquoise summer seaside with distant terraced houses and a sparkling sea on the far right. Painterly highlights, expressive warm cocoa colored fine outlines, lots of charming small details, clean editorial composition at thumbnail size. Colour palette creamy vanilla ivory #FAF8EE, custard yellow #FEECAA, peach pink #FDC0C5, caramel brown #AF7351, pale airy sky blue #D2EEF2. Luminous but decisive forms, richly shaded expressions. Composition absolutely crucial: head center 70 percent horizontal, eyes 43 percent height, hair top visible, head fills 65 percent height, little whale center 84 percent horizontal. Keep leftmost 42 percent completely simple light pale creamy sky with soft clouds and nothing else, intentional whitespace for a headline to be added later in HTML. Sky naturally blends from vanilla on the left into soft blue at the right. Widescreen panoramic banner, subjects all on right. No graphic panels, no border, no typography, no symbols that look like letters, no logos, no UI, no frame, no watermark. No existing characters.
```

</details>
