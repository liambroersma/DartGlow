"""Find WLED controllers and this Pi's own addresses on the home network."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import socket
import urllib.request
from .config import NoRedirect


def local_ipv4():
    """The Pi's LAN address. Connecting a UDP socket sends no packets."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 9))
            ip = s.getsockname()[0]
        return ip if ipaddress.ip_address(ip).is_private else None
    except OSError:
        return None


def web_addresses(port):
    name = socket.gethostname().split('.')[0]
    result = [f'http://{name}.local:{port}']
    ip = local_ipv4()
    if ip:
        result.append(f'http://{ip}:{port}')
    return result


def probe(ip, timeout=1.5):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(f'http://{ip}/json/info', timeout=timeout) as r:
            info = json.loads(r.read(65536))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict) or not isinstance(info.get('leds'), dict) or 'ver' not in info:
        return None
    if str(info.get('brand', 'WLED')) != 'WLED':
        return None
    count = info['leds'].get('count')
    return {'ip': ip, 'name': str(info.get('name') or 'WLED')[:60],
            'leds': count if type(count) is int else None, 'version': str(info['ver'])[:30]}


def scan(own_ip=None, workers=64):
    """Probe the Pi's own private /24 network for WLED. Nothing is changed on devices."""
    own_ip = own_ip or local_ipv4()
    if not own_ip:
        raise ValueError('The Pi has no home-network address to search from.')
    network = ipaddress.ip_network(own_ip + '/24', strict=False)
    if not network.is_private:
        raise ValueError('Search only works on a private home network.')
    hosts = [str(h) for h in network.hosts()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        found = [r for r in pool.map(probe, hosts) if r]
    return sorted(found, key=lambda r: ipaddress.ip_address(r['ip']))
