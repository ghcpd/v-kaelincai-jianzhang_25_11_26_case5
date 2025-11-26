import os,sys,subprocess
workspace_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, workspace_root)

env = os.environ.copy()
env['PYTHONPATH'] = workspace_root + os.pathsep + env.get('PYTHONPATH', '')
p = subprocess.Popen([sys.executable, os.path.join(workspace_root, 'tests', 'run_suite.py')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
out, _ = p.communicate()
print(out)
open(os.path.join('logs', 'run_suite_output.txt'), 'w', encoding='utf8').write(out)
