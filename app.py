from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response
import csv
import os
import logging
import requests
from requests.auth import HTTPBasicAuth
from collections import defaultdict
import time
from datetime import datetime
import xml.etree.ElementTree as ET
import statistics

from config import Config

app = Flask(__name__, static_folder='static')

#Configurações de ambiente
app.config.from_object(Config)

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Carrega os usuários do arquivo CSV - método utilizado somente em desenvolvimento
def carregar_usuarios():
    usuarios = {}
    try:
        if os.path.exists(Config.USUARIOS_CSV):
            with open(Config.USUARIOS_CSV, mode='r', encoding='utf-8') as arquivo:
                leitor = csv.DictReader(arquivo, delimiter=';')
                for linha in leitor:
                    usuarios[linha['Usuario']] = {
                        'password': linha['Senha'],
                        'team': linha['Time'],
                        'name': linha['Nome']
                    }
    except Exception as e:
        logging.error(f"Erro ao carregar usuários: {str(e)}")
    return usuarios

# Obtém os scripts disponíveis somente para o Time ao qual o usuário foi cadastrado
def obter_scripts_do_jenkins(time):
    # Se for admin, retorna vazio pois admin não tem um time específico e deve ter acesso a todos os scripts
    if time == 'Admin':
        return {}
    
    try:
        url = f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{time}/api/json"
        response = requests.get(
            url,
            auth=HTTPBasicAuth(Config.JENKINS_USER, Config.JENKINS_TOKEN),
            timeout=Config.JENKINS_TIMEOUT,
            params={'tree': 'jobs[name]'}
        )
        response.raise_for_status()
        data = response.json()
        return {f'Testes {time}': [job['name'] for job in data.get('jobs', [])]}
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro na API Jenkins para time {time}: {str(e)}")
        return {f'Testes {time}': []}

# Obtém o próximo número de build para o job
def obter_numero_da_build(time, job_name):
    try:
        url = f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{time}/job/{job_name}/api/json"
        response = requests.get(
            url,
            auth=HTTPBasicAuth(Config.JENKINS_USER, Config.JENKINS_TOKEN),
            timeout=Config.JENKINS_TIMEOUT
        )
        response.raise_for_status()
        data = response.json()
        return data.get('nextBuildNumber', 1)
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro ao obter número da build: {str(e)}")
        return 1

# Executa o job no Jenkins
def executar_job_no_jenkins(time, job_name):
    try:
        url = f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{time}/job/{job_name}/build"
        response = requests.post(
            url,
            auth=HTTPBasicAuth(Config.JENKINS_USER, Config.JENKINS_TOKEN),
            timeout=Config.JENKINS_TIMEOUT
        )
        if response.status_code == 201:
            return True, None
        else:
            error_msg = f"Falha ao executar job. Status: {response.status_code}"
            logging.error(error_msg)
            return False, error_msg
    except requests.exceptions.RequestException as e:
        error_msg = f"Erro na comunicação com Jenkins: {str(e)}"
        logging.error(error_msg)
        return False, error_msg

# Verifica o status de uma build construída
def verificar_status_da_build(time, job_name, build_number):
    try:
        url = f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{time}/job/{job_name}/{build_number}/api/json"
        response = requests.get(
            url,
            auth=HTTPBasicAuth(Config.JENKINS_USER, Config.JENKINS_TOKEN),
            timeout=Config.JENKINS_TIMEOUT
        )
        if response.status_code == 200:
            data = response.json()
            return {
                'building': data.get('building', False),
                'result': data.get('result', 'IN_PROGRESS'),
                'url': data.get('url', '')
            }
        return {'building': True, 'result': 'IN_PROGRESS', 'url': ''}
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro ao verificar status da build: {str(e)}")
        return {'building': True, 'result': 'IN_PROGRESS', 'url': ''}

# Obtém o histórico de builds para o job específico (referente ao Time do usuário)
def obter_historico_builds(time, job_name, limit=5):
    try:
        url = f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{time}/job/{job_name}/api/json"
        response = requests.get(
            url,
            auth=HTTPBasicAuth(Config.JENKINS_USER, Config.JENKINS_TOKEN),
            timeout=Config.JENKINS_TIMEOUT,
            params={'tree': 'builds[number,url,result,timestamp,id,building]'}
        )
        response.raise_for_status()
        data = response.json()
        
        builds = []
        for build in data.get('builds', [])[:limit]:
            builds.append({
                'job_name': job_name,
                'build_number': build['number'],
                'status': 'STARTED' if build.get('building') else 'FINISHED',
                'result': build.get('result', 'IN_PROGRESS'),
                'start_time': build['timestamp']/1000,
                'url': build['url']
            })
        return builds
    except requests.exceptions.RequestException as e:
        logging.error(f"Erro ao obter histórico de builds: {str(e)}")
        return []

# Cálculo das métricas de performance à partir do arquivo jtl gerado
def calcular_metricas_jtl(team, script_name, build_number):
    try:
        # Caminho do arquivo JTL
        jtl_path = Config.JTL_BASE_PATH / team / f"{script_name}.jtl"
        
        if not jtl_path.exists():
            logging.warning(f"Arquivo JTL não encontrado: {jtl_path}")
            return None
            
        tree = ET.parse(jtl_path)
        root = tree.getroot()
        
        builds = defaultdict(list)
        for http_sample in root.findall('.//httpSample'):
            t = float(http_sample.get('t', 0))
            rc = http_sample.get('rc', '0')
            rc = int(rc) if rc.isdigit() else 0
            success = http_sample.get('s', 'false').lower() == 'true'
            tn_text = http_sample.get('tn', '')
            
            try:
                tn = int(tn_text.split('(')[1].split(')')[0]) if '(' in tn_text else 0
            except (IndexError, ValueError):
                tn = 0
            
            builds[tn].append({
                't': t,
                'rc': rc,
                'success': success
            })
        
        if build_number not in builds:
            logging.warning(f"Build {build_number} não encontrada no arquivo JTL")
            return None
            
        build_data = builds[build_number]
        if not build_data:
            logging.warning(f"Nenhum dado encontrado para build {build_number}")
            return None
            
        tempos = [req['t'] for req in build_data]
        tempos_sorted = sorted(tempos)
        count = len(build_data)
        errors = sum(1 for req in build_data if not req['success'])
        error_rate = (errors / count) * 100 if count > 0 else 0
        
        # Percentil 90
        if count > 0:
            position = 0.9 * (count - 1)
            lower_index = int(position)
            fraction = position - lower_index
            
            if lower_index + 1 < count:
                p90 = tempos_sorted[lower_index] + fraction * (tempos_sorted[lower_index + 1] - tempos_sorted[lower_index])
            else:
                p90 = tempos_sorted[lower_index]
        else:
            p90 = 0
        
        total_time = sum(tempos) / 1000
        throughput = count / total_time if total_time > 0 else 0
        
        return {
            'build_number': build_number,
            'total_requests': count,
            'error_rate': round(error_rate, 2),
            'response_time_p90': round(p90, 2),
            'response_time_min': round(min(tempos), 2),
            'response_time_max': round(max(tempos), 2),
            'response_time_avg': round(statistics.mean(tempos), 2),
            'throughput': round(throughput, 2)
        }
        
    except Exception as e:
        logging.error(f"Erro ao calcular métricas JTL: {str(e)}")
        return None

# Obtém o histórico de métricas de performance do job
def obter_metricas_historicas(team, script_name, limit=5):
    try:
        builds = obter_historico_builds(team, script_name, limit)
        if not builds:
            return []
            
        metricas = []
        for build in builds:
            if build['status'] == 'FINISHED':
                metrica = calcular_metricas_jtl(team, script_name, build['build_number'])
                if metrica:
                    metrica['result'] = build['result']
                    metrica['start_time'] = build['start_time']
                    metricas.append(metrica)
        
        return metricas
        
    except Exception as e:
        logging.error(f"Erro ao obter histórico de métricas: {str(e)}")
        return []

@app.template_filter('datetime')
def format_datetime(value, format='%d/%m/%Y %H:%M:%S'):
    # Filtro para formatar datas
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value).strftime(format)
    return value

@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# Rota de login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        usuarios = carregar_usuarios()
        
        if username in usuarios and usuarios[username]['password'] == password:
            session['username'] = username
            session['team'] = usuarios[username]['team']
            session['name'] = usuarios[username]['name']
            session['build_history'] = []
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Credenciais inválidas', 'danger')
    return render_template('login.html')

# Rota para dashboard
@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'username' not in session:
        return redirect(url_for('login'))

    selected_script = None
    build_history = []
    metricas_historicas = []
    
    # Se for admin, busca scripts de todos os times
    if session['team'] == 'Admin':
        available_scripts = defaultdict(list)
        usuarios = carregar_usuarios()
        times_unicos = {usuario['team'] for usuario in usuarios.values() if usuario['team'] != 'Admin'}
        
        for team_name in times_unicos:
            scripts_time = obter_scripts_do_jenkins(team_name)
            if scripts_time:
                available_scripts[f'Testes {team_name}'] = scripts_time[f'Testes {team_name}']
    else:
        available_scripts = obter_scripts_do_jenkins(session['team'])

    if request.method == 'GET' and 'script' in request.args:
        selected_script = request.args.get('script').strip()
        session['selected_script'] = selected_script
        
        team_for_script = session['team']
        if session['team'] == 'Admin':
            for team_name, scripts in available_scripts.items():
                if selected_script in scripts:
                    if team_name.startswith('Testes '):
                        team_for_script = team_name.replace('Testes ', '')
                    break
        
        build_history = obter_historico_builds(team_for_script, selected_script)
        session['build_history'] = build_history
        metricas_historicas = obter_metricas_historicas(team_for_script, selected_script)

    elif request.method == 'POST' and 'script' in request.form:
        selected_script = request.form['script'].strip()
        session['selected_script'] = selected_script
        
        if 'build_info' in session and session['build_info'].get('status') == 'STARTED':
            flash('Já existe um teste em andamento. Aguarde a conclusão.', 'warning')
        elif selected_script:
            team_for_script = session['team']
            if session['team'] == 'Admin':
                for team_name, scripts in available_scripts.items():
                    if selected_script in scripts:
                        if team_name.startswith('Testes '):
                            team_for_script = team_name.replace('Testes ', '')
                        break
            
            build_history = obter_historico_builds(team_for_script, selected_script)
            session['build_history'] = build_history
            metricas_historicas = obter_metricas_historicas(team_for_script, selected_script)
            
            build_number = obter_numero_da_build(team_for_script, selected_script)
            success, error_msg = executar_job_no_jenkins(team_for_script, selected_script)
            
            if success:
                new_build = {
                    'job_name': selected_script,
                    'build_number': build_number,
                    'status': 'STARTED',
                    'start_time': time.time(),
                    'url': f"{Config.JENKINS_API_URL}{Config.JENKINS_PREFIX}job/{team_for_script}/job/{selected_script}/{build_number}/"
                }
                session['build_info'] = new_build
                updated_history = [new_build] + build_history[:4]
                session['build_history'] = updated_history
                
                flash(f'Teste "{selected_script}" (Build #{build_number}) iniciado!', 'success')
                return redirect(url_for('monitor_build'))
            else:
                flash(f'Falha ao iniciar teste: {error_msg}', 'danger')

    elif request.method == 'GET' and 'selected_script' in session:
        selected_script = session['selected_script']
        
        team_for_script = session['team']
        if session['team'] == 'Admin':
            for team_name, scripts in available_scripts.items():
                if selected_script in scripts:
                    if team_name.startswith('Testes '):
                        team_for_script = team_name.replace('Testes ', '')
                    break
        
        build_history = obter_historico_builds(team_for_script, selected_script)
        session['build_history'] = build_history
        metricas_historicas = obter_metricas_historicas(team_for_script, selected_script)

    if request.method == 'GET' and 'build_info' in session and session['build_info'].get('status') == 'STARTED':
        team_for_build = session['team']
        if session['team'] == 'Admin':
            for team_name, scripts in available_scripts.items():
                if session['build_info']['job_name'] in scripts:
                    if team_name.startswith('Testes '):
                        team_for_build = team_name.replace('Testes ', '')
                    break
        
        status = verificar_status_da_build(
            team_for_build,
            session['build_info']['job_name'],
            session['build_info']['build_number']
        )
        
        if not status['building']:
            session['build_info']['status'] = 'FINISHED'
            session['build_info']['result'] = status['result']
            session['build_info']['url'] = status['url']
            
            updated_history = []
            for build in session['build_history']:
                if (build['job_name'] == session['build_info']['job_name'] and 
                    build['build_number'] == session['build_info']['build_number']):
                    build.update({
                        'status': 'FINISHED',
                        'result': session['build_info']['result'],
                        'url': session['build_info']['url']
                    })
                updated_history.append(build)
            session['build_history'] = updated_history
            
            flash(f'Build #{session["build_info"]["build_number"]} finalizada: {status["result"]}', 'info')

    response = make_response(render_template(
        'home.html',
        username=session.get('name', ''),
        team=session.get('team', ''),
        scripts=available_scripts,
        build_info=session.get('build_info'),
        build_history=session.get('build_history', []),
        selected_script=session.get('selected_script', ''),
        metricas_historicas=metricas_historicas
    ))
    
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    return response

# Rota de monitoramento da build em construção
@app.route('/monitor_build')
def monitor_build():
    if 'username' not in session:
        return redirect(url_for('login'))

    if 'build_info' not in session or session['build_info'].get('status') != 'STARTED':
        return redirect(url_for('dashboard'))

    team_for_build = session['team']
    if session['team'] == 'Admin':
        usuarios = carregar_usuarios()
        times_unicos = {usuario['team'] for usuario in usuarios.values() if usuario['team'] != 'Admin'}
        available_scripts = defaultdict(list)
        
        for team_name in times_unicos:
            scripts_time = obter_scripts_do_jenkins(team_name)
            if scripts_time:
                available_scripts[f'Testes {team_name}'] = scripts_time[f'Testes {team_name}']
        
        for team_name, scripts in available_scripts.items():
            if session['build_info']['job_name'] in scripts:
                if team_name.startswith('Testes '):
                    team_for_build = team_name.replace('Testes ', '')
                break

    status = verificar_status_da_build(
        team_for_build,
        session['build_info']['job_name'],
        session['build_info']['build_number']
    )
    
    if not status['building']:
        session['build_info']['status'] = 'FINISHED'
        session['build_info']['result'] = status['result']
        session['build_info']['url'] = status['url']
        
        updated_history = []
        for build in session['build_history']:
            if (build['job_name'] == session['build_info']['job_name'] and 
                build['build_number'] == session['build_info']['build_number']):
                build.update({
                    'status': 'FINISHED',
                    'result': session['build_info']['result'],
                    'url': session['build_info']['url']
                })
            updated_history.append(build)
        session['build_history'] = updated_history
        
        flash(f'Build #{session["build_info"]["build_number"]} finalizada: {status["result"]}', 'info')
        return redirect(url_for('dashboard'))
    
    response = make_response(render_template(
        'monitor_build.html',
        build_info=session['build_info'],
        selected_script=session['build_info']['job_name']
    ))
    
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    return response

# Rota de logout
@app.route('/logout')
def logout():
    """Rota para logout"""
    session.clear()
    flash('Sessão encerrada com sucesso', 'info')
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)