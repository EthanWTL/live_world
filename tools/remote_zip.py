"""List / extract members from a (possibly split) remote zip via HTTP Range requests.
Usage:
  python -I remote_zip.py list  URL1 [URL2 ...]            # parts in order (concatenated == one zip)
  python -I remote_zip.py get   OUTDIR MEMBER URL1 [URL2 ...]
  python -I remote_zip.py grep  PATTERN URL1 [URL2 ...]
"""
import io, sys, zipfile, re, os, requests, bisect

S = requests.Session()
S.headers['User-Agent'] = 'Mozilla/5.0 (research-dataset-survey)'

def resolve(url):
    r = S.head(url, allow_redirects=True, timeout=60)
    size = int(r.headers.get('Content-Length', 0))
    # HF xet bridge may not give length on HEAD; fall back to GET range 0-0
    if not size or r.status_code >= 400:
        r = S.get(url, headers={'Range': 'bytes=0-0'}, allow_redirects=True, timeout=60, stream=True)
        cr = r.headers.get('Content-Range', '')
        size = int(cr.split('/')[-1]) if '/' in cr else int(r.headers.get('Content-Length', 0))
        r.close()
    return r.url, size

class MultiHTTP(io.RawIOBase):
    def __init__(self, urls, block=1 << 20):
        self.parts = [resolve(u) for u in urls]
        self.starts = []
        acc = 0
        for _, sz in self.parts:
            self.starts.append(acc); acc += sz
        self.size = acc
        self.pos = 0
        self.block = block
        self.cache = {}
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        if whence == 0: self.pos = off
        elif whence == 1: self.pos += off
        else: self.pos = self.size + off
        return self.pos
    def _fetch(self, start, end):  # inclusive end, global offsets
        out = bytearray()
        while start <= end:
            i = bisect.bisect_right(self.starts, start) - 1
            url, sz = self.parts[i]
            lo = start - self.starts[i]
            hi = min(end - self.starts[i], sz - 1)
            for attempt in range(8):
                try:
                    r = S.get(url, headers={'Range': f'bytes={lo}-{hi}'}, timeout=120)
                    if r.status_code == 429 or r.status_code >= 500:
                        import time; time.sleep(5 * (attempt + 1)); continue
                    if r.status_code in (200, 206):
                        data = r.content
                        if r.status_code == 200:  # server ignored range
                            data = data[lo:hi + 1]
                        break
                except Exception as e:
                    print('retry', e, file=sys.stderr)
            else:
                raise IOError('fetch failed')
            out += data
            start += len(data)
            if not data: break
        return bytes(out)
    def read(self, n=-1):
        if n is None or n < 0: n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0: return b''
        if n >= self.block:
            data = self._fetch(self.pos, self.pos + n - 1)
        else:
            b0 = self.pos // self.block
            b1 = (self.pos + n - 1) // self.block
            buf = bytearray()
            for b in range(b0, b1 + 1):
                if b not in self.cache:
                    if len(self.cache) > 64: self.cache.clear()
                    s = b * self.block
                    self.cache[b] = self._fetch(s, min(s + self.block, self.size) - 1)
                buf += self.cache[b]
            off = self.pos - b0 * self.block
            data = bytes(buf[off:off + n])
        self.pos += len(data)
        return data
    def readinto(self, b):
        d = self.read(len(b)); b[:len(d)] = d; return len(d)

def main():
    cmd = sys.argv[1]
    if cmd == 'list':
        f = MultiHTTP(sys.argv[2:]); z = zipfile.ZipFile(f)
        for i in z.infolist(): print(i.file_size, i.compress_size, i.filename)
    elif cmd == 'grep':
        pat = re.compile(sys.argv[2]); f = MultiHTTP(sys.argv[3:]); z = zipfile.ZipFile(f)
        names = z.namelist(); print('total members', len(names), file=sys.stderr)
        for i in z.infolist():
            if pat.search(i.filename): print(i.file_size, i.filename)
    elif cmd == 'get':
        outdir, member = sys.argv[2], sys.argv[3]
        f = MultiHTTP(sys.argv[4:]); z = zipfile.ZipFile(f)
        info = z.getinfo(member)
        dst = os.path.join(outdir, os.path.basename(member))
        with z.open(info) as src, open(dst, 'wb') as out:
            while True:
                chunk = src.read(1 << 22)
                if not chunk: break
                out.write(chunk)
        print('wrote', dst, os.path.getsize(dst))

if __name__ == '__main__':
    main()

def getmany(outdir, pattern, urls, limit=100000):
    pat = re.compile(pattern)
    f = MultiHTTP(urls); z = zipfile.ZipFile(f)
    infos = [i for i in z.infolist() if pat.search(i.filename) and not i.is_dir()]
    infos.sort(key=lambda i: i.header_offset)
    infos = infos[:limit]
    print('matched', len(infos), file=sys.stderr)
    for i in infos:
        dst = os.path.join(outdir, i.filename.replace('/', '__'))
        with z.open(i) as src, open(dst, 'wb') as out:
            out.write(src.read())
    print('done', len(infos))

if __name__ == '__main__' and sys.argv[1] == 'getmany':
    getmany(sys.argv[2], sys.argv[3], sys.argv[4:])
