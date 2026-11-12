from html.parser import HTMLParser
from pathlib import Path
import urllib.request
from urllib.parse import urljoin

url='https://www.synergy17.com/support.html'
source=urllib.request.urlopen(url).read().decode()
Path('research/support-source.html').write_text(source,encoding='utf-8')
class Links(HTMLParser):
    def handle_starttag(self,tag,attrs):
        for name,value in attrs:
            if name in ('href','src','onclick') and any(k in value.lower() for k in ('gcc','vlcd','usb','2.30','driver')):
                print(name,urljoin(url,value))
Links().feed(source)
