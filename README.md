# TestWing - Framework de Testes de Performance

Framework desenvolvido para o MBA de Engenharia de Software da USP Esalq como parte do Trabalho de Conclusão de Curso.

## Sobre o Projeto

O TestWing é um framework desenvolvido para simplificar a integração de testes de performance em pipelines CI/CD. A solução oferece uma interface web intuitiva para execução e visualização de resultados de testes de performance utilizando JMeter e Jenkins.

### Contexto Acadêmico

Este projeto foi desenvolvido como parte do Trabalho de Conclusão do MBA em Engenharia de Software da USP Esalq, com o título "Desenvolvimento de Framework para Integração de Testes de Performance em Pipelines CI/CD".

### Principais Características

- Interface web intuitiva para execução de testes
- Integração com Jenkins para orquestração de builds
- Visualização de métricas de performance (tempo de resposta, throughput, taxa de erro)
- Controle de acesso por equipes
- Histórico de execuções com gráficos comparativos

## Pré-requisitos

- Python 3.8+
- Jenkins com API habilitada
- Apache JMeter
- Git

## Instalação e Configuração

- 1. Clone o repositório

- 2. pip install -r requirements.txt

- 3. edite o arquivo config.py com as informações referente ao seu ambiente

- 4. crie/edite o arquivo usuarios.csv com os usuários que desejar

- 5. A esturuta no Jenkins deve ser TestWing/Nome do Time/Nome do script
