"""Định dạng số, tiền, khối lượng theo kiểu Việt Nam (dấu chấm ngăn nghìn, dấu phẩy thập phân)."""
import math


def js_round(x):
    return math.floor(x + 0.5)


def num(n, d=0):
    if n is None:
        return ''
    n = js_round(n * 10 ** d) / 10 ** d if d else js_round(n)
    s = f'{n:,.{d}f}'.replace(',', '\x00').replace('.', ',').replace('\x00', '.')
    if d and ',' in s:
        s = s.rstrip('0').rstrip(',')
    return s


def vnd(n):
    """Làm tròn đến trăm đồng, ví dụ 1.234.500đ."""
    if n is None:
        return ''
    return num(js_round(n / 100) * 100) + 'đ'


def kfmt(v):
    if v >= 1e6:
        return num(v / 1e6, 2) + 'tr'
    return (num(v / 1000) + 'k') if v else '0'


def qty(ing, q):
    u = ing['u']
    if u == 'g':
        return num(q / 1000, 2) + ' kg' if q >= 1000 else num(q) + ' g'
    if u == 'ml':
        return num(q / 1000, 2) + ' lít' if q >= 1000 else num(q) + ' ml'
    return num(q, 1) + ' ' + u


def per_unit(ing):
    if ing['pricePer'] == 1:
        return ing['u']
    return 'kg' if ing['u'] == 'g' else 'lít'
