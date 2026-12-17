# -*- coding: utf-8 -*-
"""出方案本 (planbook): 一条指令把 DWG/DXF 按 CAD 打印规则出图。

流程：
  1) 图框识别：读 DXF，找所有 A 系列横版矩形(比例≈√2=1.414)，按中心点聚类 = 图框。
     没有图框/只有方框无标题栏时，回退为整张 contentBox 按 A4 横版输出。
  2) 目录页：若检出“目录”字样且其所在框为独立页，置于首位(本工具不强制)。
  3) 白底灰度：底色换白；AutoCAD 默认色(深底白线)反转成黑；其余颜色按
     0.299R+0.587G+0.114B 转灰度。
  4) 每框等比例套 A4 横版，四周留白 >= 1.5cm；按图面顺序编号 01..N 的 PNG，
     并合并为一个 PDF。

依赖：python + ezdxf + numpy + Pillow；cadcraft-cli（随本 skill 的 bin/ 提供）。
用法：
  python planbook.py <图纸.dwg|图纸.dxf> --out <输出目录> [--python <py exe>]
                    [--dpi 300] [--margin-cm 1.5] [--no-detect]
"""
import os, sys, glob, hashlib, subprocess, argparse, time, re

def find_root():
    here = os.path.dirname(os.path.abspath(__file__))
    p = here
    while True:
        if os.path.exists(os.path.join(p, 'server', 'scanner.js')):
            return p
        np = os.path.dirname(p)
        if np == p:
            return here
        p = np

ROOT = find_root()

def find_cli():
    g = glob.glob(os.path.join(ROOT, 'bin', 'cadcraft', '*', 'cadcraft-cli.exe'))
    if not g:
        g = glob.glob(os.path.join(ROOT, 'bin', 'cadcraft', '**', 'cadcraft-cli.exe'), recursive=True)
    if not g:
        g = glob.glob(os.path.join(ROOT, 'bin', 'cadcraft', '**', 'cadcraft-cli*'), recursive=True)
    return sorted(g)[0] if g else None

def resolve_dxf(src):
    """DWG -> 复用 skill 缓存里的 converted.dxf；DXF 直接用源文件。"""
    src = os.path.abspath(src)
    if src.lower().endswith('.dxf'):
        return src
    h = hashlib.sha1(src.encode('utf-8')).hexdigest()[:12]
    cache = os.path.join(ROOT, 'server', 'cache', 'skill', h, 'converted.dxf')
    if os.path.exists(cache):
        return cache
    # 让 cad.mjs 生成转换产物（summary 会触发 DWG->DXF 转换）
    cad = os.path.join(ROOT, 'scripts', 'cad.mjs')
    subprocess.run(['node', cad, 'summary', src], capture_output=True, text=True, timeout=300)
    if os.path.exists(cache):
        return cache
    # 兜底：搜缓存里最新的 converted.dxf
    g = glob.glob(os.path.join(ROOT, 'server', 'cache', 'skill', '*', 'converted.dxf'))
    if g:
        return sorted(g, key=os.path.getmtime)[-1]
    raise RuntimeError('无法获取 DXF：DWG 转换失败')

def detect_frames_geometric(dxf):
    """[纯几何口径] 检测 A 系列横版图框矩形，返回 [(x0,y0,x1,y1), ...]。
    LWPOLYLINE 闭合4点 -> 外接矩形 -> 比例≈√2 -> 尺寸聚类 -> 每簇取最大外框。
    注意：两个图框共用边线时可能被合并成一个，需由 detect_frames 用标题栏校正。"""
    import ezdxf
    doc = ezdxf.readfile(dxf)
    msp = doc.modelspace()
    rects = []
    for e in msp.query('LWPOLYLINE'):
        pts = [(q[0], q[1]) for q in e.get_points('xy')]
        if len(pts) < 4:
            continue
        if len(pts) > 4 and abs(pts[0][0]-pts[-1][0]) < 1e-6 and abs(pts[0][1]-pts[-1][1]) < 1e-6:
            pts = pts[:-1]
        xs = [x for x, y in pts]; ys = [y for x, y in pts]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        w, h = x1-x0, y1-y0
        if w <= 0 or h <= 0:
            continue
        r = w/h
        if 1.35 < r < 1.50:  # A 系列横版 √2
            rects.append((x0, y0, x1, y1, w, h))
    if not rects:
        return []
    # 尺寸众数簇：图框通常成批同尺寸；保留数量最多的尺寸簇附近(容差±30%)，
    # 滤掉图框内部的标题栏小格、图例小框等噪声。自适应，不写死尺寸。
    from collections import Counter
    size_count = Counter((round(w/500)*500, round(h/500)*500) for _, _, _, _, w, h in rects)
    (bw, bh), _ = size_count.most_common(1)[0]
    rects = [r for r in rects if 0.70 <= r[4]/bw <= 1.30 and 0.70 <= r[5]/bh <= 1.30]
    clusters = []
    for x0, y0, x1, y1, w, h in rects:
        cx, cy = (x0+x1)/2, (y0+y1)/2
        hit = None
        for cl in clusters:
            if abs(cl['cx']-cx) < 3000 and abs(cl['cy']-cy) < 3000:
                hit = cl; break
        if hit is None:
            clusters.append({'cx': cx, 'cy': cy, 'm': [(x0, y0, x1, y1, w, h)]})
        else:
            hit['m'].append((x0, y0, x1, y1, w, h))
    frames = []
    for cl in clusters:
        outer = max(cl['m'], key=lambda t: t[4]*t[5])
        frames.append(outer[:4])
    # 图面自然顺序：主流尺寸框按 Y 升序(视觉上到下)、X 升序(左到右)；
    # 尺寸明显偏离众数的离群框(如阁楼小框、缩放大框)排到末尾。
    def sk(f):
        return (round(f[3], -4), f[0])
    mainstream = [f for f in frames if abs((f[2]-f[0])-bw)/bw <= 0.15]
    outliers = [f for f in frames if abs((f[2]-f[0])-bw)/bw > 0.15]
    mainstream.sort(key=sk)
    outliers.sort(key=sk)
    frames = mainstream + outliers
    return frames


def _dedup_pts(pts, tol=200):
    out = []
    for p in pts:
        if not any(abs(p[0]-q[0]) < tol and abs(p[1]-q[1]) < tol for q in out):
            out.append(p)
    return out


def detect_titleblock_anchors(dxf, geo_frames):
    """返回 (anchors, source)：每个图框恰一个标题栏锚点。
    优先级：版权声明文字(每框一处) > 图签块INSERT(每框一次)。
    标题栏数量是图框真值——两个图框共用边线时几何会合并，但标题栏不会。"""
    import ezdxf
    from collections import defaultdict
    doc = ezdxf.readfile(dxf); msp = doc.modelspace()
    # --- 信号1：版权声明文字（图签的一部分，每框一处，最可靠） ---
    copy_pts = []
    for e in msp.query('TEXT MTEXT'):
        try:
            s = e.dxf.text if e.dxftype() == 'TEXT' else e.text
            s = s.replace('\n', ' ').replace('\\P', ' ')
            if ('翻印' in s or '未经本公司' in s or ('版权' in s and '所有' in s)):
                ip = e.dxf.insert
                copy_pts.append((ip.x, ip.y))
        except Exception:
            pass
    copy_pts = _dedup_pts(copy_pts)
    if len(copy_pts) >= 2:
        return copy_pts, 'copyright'
    # --- 信号2：图签块 INSERT（每框插一次，插入点落在框内） ---
    ins = defaultdict(list)
    for e in msp.query('INSERT'):
        try:
            ins[e.dxf.name].append((e.dxf.insert.x, e.dxf.insert.y))
        except Exception:
            pass
    best = None
    for name, pts in ins.items():
        k = len(pts)
        if k < 2 or k > 400:
            continue
        inr = sum(1 for (px, py) in pts
                  if any(x0-300 <= px <= x1+300 and y0-300 <= py <= y1+300
                         for x0, y0, x1, y1 in geo_frames)) / k if geo_frames else 0
        if inr < 0.85:
            continue
        if best is None or k > best[0]:
            best = (k, pts)
    if best:
        return _dedup_pts(best[1]), 'titleblock_insert'
    return [], 'none'


def detect_frames(dxf, verbose=True):
    """图框识别主入口：标题栏数量优先，防止共边图框被几何合并。
    返回 [(x0,y0,x1,y1), ...] 按图面顺序。"""
    geo = detect_frames_geometric(dxf)
    anchors, source = detect_titleblock_anchors(dxf, geo)
    N, M = len(anchors), len(geo)
    if verbose:
        print(f'[图框识别] 几何={M} 标题栏={N} 依据={source}')
    # 无标题栏信号，或两者一致：直接用几何结果（本图即此情形）
    if N == 0 or N == M:
        return geo
    # 不一致：标题栏数量为准，重建图框
    from collections import Counter
    if geo:
        bw = Counter(round(f[2]-f[0]) for f in geo).most_common(1)[0][0]
        bh = Counter(round(f[3]-f[1]) for f in geo).most_common(1)[0][0]
    else:
        bw, bh = 26796, 18947
    # 学习"锚点->图框右下角"偏移（共边合并时，未合并的框仍提供配对）
    offs = []
    for (tx, ty) in anchors:
        for (x0, y0, x1, y1) in geo:
            if x0-400 <= tx <= x1+400 and y0-400 <= ty <= y1+400:
                offs.append((x1-tx, y1-ty)); break
    if offs:
        import statistics as st
        dx = st.median(o[0] for o in offs); dy = st.median(o[1] for o in offs)
    else:
        dx = dy = 0
    if verbose:
        print(f'[图框识别] 标题栏数量优先：按 {N} 个标题栏重建图框 '
              f'(偏移 dx={dx:.0f},dy={dy:.0f}, 尺寸 {bw}x{bh})')
    rebuilt = [(tx+dx-bw, ty+dy-bh, tx+dx, ty+dy) for tx, ty in anchors]
    rebuilt.sort(key=lambda f: (round(f[1], -4), f[0]))
    return rebuilt


def frame_names(dxf, frames):
    """为每个图框提取图名（框内含“图/布置/结构”等关键字、字号最大的文字）。"""
    import ezdxf
    doc = ezdxf.readfile(dxf); msp = doc.modelspace()
    texts = []
    for e in msp.query('TEXT MTEXT'):
        try:
            if e.dxftype() == 'TEXT':
                s = e.dxf.text; ip = e.dxf.insert; h = e.dxf.height
            else:
                s = e.text; ip = e.dxf.insert; h = e.dxf.char_height
            s = s.replace('\n', ' ').replace('\\P', ' ').strip()
            if s:
                texts.append((ip.x, ip.y, h, s))
        except Exception:
            pass
    kw = ('布置图', '结构图', '定位图', '材质图', '天花图', '灯具图', '插座图',
          '给排水', '立面图', '剖面图', '平面图', '吊顶', '布置', '图')
    names = []
    texts_per_frame = []
    for (x0, y0, x1, y1) in frames:
        inside = [t for t in texts if x0-200 <= t[0] <= x1+200 and y0-200 <= t[1] <= y1+200]
        cand = [t for t in inside
                if any(k in t[3] for k in kw) and 2 <= len(t[3]) <= 15
                and '翻印' not in t[3] and '未经' not in t[3]]
        cand.sort(key=lambda t: -t[2])
        names.append(cand[0][3] if cand else '')
        texts_per_frame.append([t[3] for t in inside])
    return names, texts_per_frame

def sanitize(name, i):
    name = re.sub(r'[\\/:*?"<>|]', '', name).strip()
    return name or f'图框{i}'

BG = None
def to_white_gray(im_rgb, np, Image):
    global BG
    if BG is None:
        BG = np.array([33, 40, 48], dtype=float)
    a = np.asarray(im_rgb).astype(float)
    R, G, Bc = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    bgmask = np.sqrt((R-BG[0])**2 + (G-BG[1])**2 + (Bc-BG[2])**2) < 14
    gray = 0.299*R + 0.587*G + 0.114*Bc
    sat = np.max(a, axis=2) - np.min(a, axis=2)
    whiteish = (gray > 150) & (sat < 22)
    out = np.full(gray.shape, 255, dtype='uint8')
    out[~bgmask] = gray[~bgmask].clip(0, 255).astype('uint8')
    out[whiteish & ~bgmask] = 0  # ACI7 默认色 -> 黑
    out[bgmask] = 255
    return Image.fromarray(out, 'L')

def render_one(cli, dxf, frame, name, idx, out_dir, dpi, margin_cm, np, Image):
    x0, y0, x1, y1 = frame
    tmp = os.path.join(out_dir, f'._tmp_{idx}.png')
    r = subprocess.run([cli, 'convert', dxf, tmp, '--window',
                        f'{x0},{y0},{x1},{y1}'], capture_output=True, text=True, timeout=180)
    if r.returncode != 0 or not os.path.exists(tmp):
        raise RuntimeError(f'图框{idx}渲染失败: {r.stdout} {r.stderr}')
    im = Image.open(tmp).convert('RGB')
    wr = (x1-x0)/(y1-y0)
    if round(im.height*wr) <= im.width:
        w = int(round(im.height*wr)); l = (im.width-w)//2
        crop = im.crop((l, 0, l+w, im.height))
    else:
        h = int(round(im.width/wr)); t = (im.height-h)//2
        crop = im.crop((0, t, im.width, t+h))
    os.remove(tmp)
    g = to_white_gray(crop, np, Image)
    mm_per_in = 2.54
    pw, ph = int(round(29.7*dpi)), int(round(21.0*dpi))
    mg = int(round(margin_cm/mm_per_in*dpi))
    uw, uh = pw-2*mg, ph-2*mg
    scale = min(uw/g.width, uh/g.height)
    nw, nh = int(round(g.width*scale)), int(round(g.height*scale))
    g = g.resize((nw, nh), Image.LANCZOS)
    page = Image.new('L', (pw, ph), 255)
    page.paste(g, ((pw-nw)//2, (ph-nh)//2))
    outp = os.path.join(out_dir, f'{idx:02d}_{sanitize(name, idx)}.png')
    page.save(outp, dpi=(dpi, dpi))
    return outp

def main():
    ap = argparse.ArgumentParser(description='出方案本：DWG/DXF -> A4白底灰度图集(PNG+PDF)')
    ap.add_argument('src', help='DWG 或 DXF 图纸')
    ap.add_argument('--out', default=None, help='输出目录(默认 <图纸目录>/出方案本)')
    ap.add_argument('--dpi', type=int, default=300)
    ap.add_argument('--margin-cm', type=float, default=1.5)
    ap.add_argument('--no-detect', action='store_true', help='不检测图框，整张内容按A4输出')
    ap.add_argument('--no-sort', action='store_true', help='禁用智能排序(默认按规则A/B/C排)')
    args = ap.parse_args()

    import numpy as np
    from PIL import Image

    cli = find_cli()
    if not cli:
        raise RuntimeError('未找到 cadcraft-cli')
    dxf = resolve_dxf(args.src)
    out_dir = args.out or os.path.join(os.path.dirname(os.path.abspath(args.src)), '出方案本')
    os.makedirs(out_dir, exist_ok=True)

    t0 = time.time()
    if args.no_detect:
        import ezdxf
        doc = ezdxf.readfile(dxf); head = doc.header
        # 用 contentBox 近似：从文字/实体的范围取，退化到 extents
        xs, ys = [], []
        for e in doc.modelspace().query('TEXT MTEXT LINE LWPOLYLINE ARC CIRCLE INSERT'):
            try:
                p = e.dxf.insert
                xs.append(p.x); ys.append(p.y)
            except Exception:
                pass
        if xs:
            frames = [(min(xs)-1000, min(ys)-1000, max(xs)+1000, max(ys)+1000)]
        else:
            frames = [(0, 0, 100000, 70000)]
        names = ['全图']
        texts_per_frame = [[]]
    else:
        frames = detect_frames(dxf)
        if not frames:
            # 无图框：回退整张内容 A4 横版
            return main_fallback(args, dxf, out_dir, np, Image, cli)
        names, texts_per_frame = frame_names(dxf, frames)

    # 智能排序（规则 A 建筑 / B 多专业 / C 室内图）
    if not args.no_sort:
        try:
            import sorter
            items = [{'frame': fr, 'name': nm, 'texts': tx}
                     for fr, nm, tx in zip(frames, names, texts_per_frame)]
            items = sorter.sort_items(items)
            frames = [it['frame'] for it in items]
            names = [it['name'] for it in items]
            texts_per_frame = [it['texts'] for it in items]
        except Exception as e:
            print(f'[warn] 智能排序跳过: {e}')

    print(f'检出 {len(frames)} 个 A 系列图框；DXF={dxf}')
    results = []
    for i, (fr, nm) in enumerate(zip(frames, names), 1):
        outp = render_one(cli, dxf, fr, nm, i, out_dir, args.dpi, args.margin_cm, np, Image)
        results.append(outp)
        print(f'[{i:02d}/{len(frames)}] {os.path.basename(outp)}  ({time.time()-t0:.0f}s)')

    pdf = os.path.join(out_dir, '出方案本_合并.pdf')
    pages = [Image.open(p).convert('L') for p in results]
    pages[0].save(pdf, 'PDF', resolution=float(args.dpi), save_all=True, append_images=pages[1:])
    print(f'PDF -> {pdf} ({os.path.getsize(pdf)/1024/1024:.1f}MB) 总耗时{time.time()-t0:.0f}s')
    print('RESULT_JSON=' + __import__('json').dumps(
        {'frames': len(frames), 'png': results, 'pdf': pdf}, ensure_ascii=False))

def main_fallback(args, dxf, out_dir, np, Image, cli):
    """无图框：按整张绘图内容 A4 横版、留白>=1.5cm 输出。"""
    import ezdxf
    doc = ezdxf.readfile(dxf)
    xs, ys = [], []
    for e in doc.modelspace().query('TEXT MTEXT LINE LWPOLYLINE ARC CIRCLE INSERT'):
        try:
            p = e.dxf.insert; xs.append(p.x); ys.append(p.y)
        except Exception:
            pass
    if not xs:
        xs = [0, 100000]; ys = [0, 70000]
    frame = (min(xs)-500, min(ys)-500, max(xs)+500, max(ys)+500)
    outp = render_one(cli, dxf, frame, '全图', 1, out_dir, args.dpi, args.margin_cm, np, Image)
    pdf = os.path.join(out_dir, '出方案本_合并.pdf')
    Image.open(outp).convert('L').save(pdf, 'PDF', resolution=float(args.dpi))
    print('未检出 A 系列图框 -> 整张内容按 A4 横版输出')
    print('RESULT_JSON=' + __import__('json').dumps(
        {'frames': 0, 'fallback': True, 'png': [outp], 'pdf': pdf}, ensure_ascii=False))

if __name__ == '__main__':
    main()
