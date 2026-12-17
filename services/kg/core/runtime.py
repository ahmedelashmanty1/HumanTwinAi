"""Load bundled Ladybug (maintained fork of Kuzu) for Windows Python 3.11/3.12 without changing global Python."""
import importlib.util,pathlib,sys,subprocess,os
ROOT=pathlib.Path(__file__).resolve().parent.parent
ENGINE_VERSION='0.23.1'
def ensure_graph():
 if sys.platform=='win32' and (ROOT/'wheels'/'openssl').is_dir():
  os.add_dll_directory(str(ROOT/'wheels'/'openssl'))  # Ladybug needs OpenSSL 3 DLLs on Windows
 if not importlib.util.find_spec('ladybug'):
  if sys.platform!='win32' or sys.version_info[:2] not in [(3,11),(3,12)]:
   raise RuntimeError('Install ladybug=='+ENGINE_VERSION+' for this Python, or use the included Windows launcher with Python 3.11/3.12.')
  target=ROOT/'.runtime'/('lb_py'+str(sys.version_info.major)+str(sys.version_info.minor))
  sys.path.insert(0,str(target))
  if not importlib.util.find_spec('ladybug'):
   target.mkdir(parents=True,exist_ok=True)
   subprocess.run([sys.executable,'-m','pip','install','--no-index','--no-deps','--find-links',str(ROOT/'wheels'),'--target',str(target),'ladybug=='+ENGINE_VERSION],check=True)
   importlib.invalidate_caches()
 import ladybug
 return ladybug
ensure_kuzu=ensure_graph  # old name kept so existing imports still work
def engine_label():
 return 'Ladybug '+getattr(ensure_graph(),'__version__',ENGINE_VERSION)
def open_db(read_only=True):
 lb=ensure_graph()
 return lb.Database(str(ROOT/'humantwin.lbug'),read_only=read_only,buffer_pool_size=128*1024*1024,max_num_threads=2)
