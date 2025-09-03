import os
from pathlib import Path

# Configurações básicas da aplicação
class Config:
    SECRET_KEY = os.environ.get('FLASK_SECRET_KEY', 'dev-key')
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    
    # Configurações do Jenkins
    JENKINS_API_URL = os.environ.get('JENKINS_URL', 'url-configurada-jenkins-ambiente').rstrip('/') + '/'
    JENKINS_USER = os.environ.get('JENKINS_USER', 'usuário-jenkins-configurado-ambiente')
    JENKINS_TOKEN = os.environ.get('JENKINS_TOKEN', 'your-jenkins-token-here')
    JENKINS_PREFIX = 'job/TestWing/' #estrutura do jenkins deve serguir o padrao /TestWing/job/"Nome do time"/job/"Nome do script"/
    JENKINS_TIMEOUT = 10
    
    # Configurações de arquivos
    USUARIOS_CSV = 'usuarios.csv'
    MAX_BUILD_HISTORY = 5
    
    # Configurações de paths
    JTL_BASE_PATH = Path("C:/Users/.../TestWing/Result/") #configurar path onde está localizado o arquivo .jtl gerado pelo JMETER