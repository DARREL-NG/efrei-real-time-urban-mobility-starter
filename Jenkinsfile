// Pipeline CI/CD — Real-Time Urban Mobility Intelligence
// Checkout -> Préparation -> Tests -> SonarQube + Quality Gate -> Build Docker -> Publication Docker Hub
// -> Déploiement Kubernetes -> Vérification
//
// Credentials Jenkins requis (aucune valeur dans le dépôt) :
//   dockerhub          Username/password (token d'accès Docker Hub)
//   kubeconfig         Secret file      (accès au cluster Kubernetes cible)
//   postgres-password  Secret text
//   grafana-password   Secret text
//   sonar-token        Secret text      (utilisé par la configuration du serveur "sonarqube")

pipeline {
  agent any

  options {
    timestamps()
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '20'))
    timeout(time: 60, unit: 'MINUTES')
  }

  triggers {
    // Jenkins local sans URL publique : scrutation du dépôt GitHub (remplaçable par un webhook)
    pollSCM('H/2 * * * *')
  }

  parameters {
    booleanParam(name: 'DEPLOY', defaultValue: true, description: 'Déployer la version validée sur Kubernetes')
  }

  environment {
    DOCKERHUB_REPO_PREFIX = 'urban-mobility'
    PIP_DISABLE_PIP_VERSION_CHECK = '1'
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script {
          env.SHORT_SHA = sh(returnStdout: true, script: 'git rev-parse --short=7 HEAD').trim()
          // Tag traçable : numéro de build + commit (ex. 42-1a2b3c4)
          env.IMAGE_TAG = "${env.BUILD_NUMBER}-${env.SHORT_SHA}"
          currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.SHORT_SHA}"
        }
        sh 'git log -1 --pretty="%h %an : %s"'
      }
    }

    stage('Préparation') {
      parallel {
        stage('Python') {
          steps {
            sh '''
              python3 -m venv .venv
              . .venv/bin/activate
              pip install -q -r requirements-dev.txt
            '''
          }
        }
        stage('Frontend') {
          steps {
            dir('frontend') { sh 'npm ci --no-audit --no-fund' }
          }
        }
      }
    }

    stage('Tests') {
      parallel {
        stage('Tests Python + couverture') {
          steps {
            sh '. .venv/bin/activate && python -m pytest'
          }
          post {
            always { junit allowEmptyResults: false, testResults: 'reports/junit.xml' }
          }
        }
        stage('Tests frontend + couverture') {
          steps {
            dir('frontend') { sh 'npx vitest run --coverage' }
          }
        }
      }
    }

    stage('Analyse SonarQube') {
      steps {
        withSonarQubeEnv('sonarqube') {
          sh "sonar-scanner -Dsonar.projectVersion=${env.IMAGE_TAG} -Dsonar.scm.revision=${env.GIT_COMMIT}"
        }
      }
    }

    stage('Quality Gate') {
      steps {
        // Bloque la suite du pipeline si le Quality Gate n'est pas "Passed"
        timeout(time: 10, unit: 'MINUTES') {
          waitForQualityGate abortPipeline: true
        }
      }
    }

    stage('Build Docker') {
      steps {
        withCredentials([usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
          sh '''
            set -e
            BUILD_ARGS="--build-arg VERSION=$IMAGE_TAG --build-arg VCS_REF=$GIT_COMMIT --pull"
            docker build $BUILD_ARGS -f backend/Dockerfile       -t "$DH_USER/${DOCKERHUB_REPO_PREFIX}-backend:$IMAGE_TAG" .
            docker build $BUILD_ARGS -f data_pipeline/Dockerfile -t "$DH_USER/${DOCKERHUB_REPO_PREFIX}-etl:$IMAGE_TAG" .
            docker build $BUILD_ARGS                             -t "$DH_USER/${DOCKERHUB_REPO_PREFIX}-frontend:$IMAGE_TAG" frontend
          '''
        }
      }
    }

    stage('Publication Docker Hub') {
      steps {
        withCredentials([usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
          sh '''
            set -e
            echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
            for c in backend etl frontend; do
              img="$DH_USER/${DOCKERHUB_REPO_PREFIX}-$c"
              docker push "$img:$IMAGE_TAG"
              docker tag "$img:$IMAGE_TAG" "$img:latest"
              docker push "$img:latest"
              docker inspect --format '{{index .RepoDigests 0}}' "$img:$IMAGE_TAG"
            done
          '''
        }
      }
      post {
        always { sh 'docker logout || true' }
      }
    }

    stage('Déploiement Kubernetes') {
      when { expression { params.DEPLOY } }
      steps {
        withCredentials([
          usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN'),
          file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG'),
          string(credentialsId: 'postgres-password', variable: 'POSTGRES_PASSWORD'),
          string(credentialsId: 'grafana-password', variable: 'GRAFANA_ADMIN_PASSWORD')
        ]) {
          sh '''
            set -e
            chmod +x scripts/*.sh
            scripts/create-secrets.sh
            scripts/deploy.sh "$DH_USER" "$IMAGE_TAG"
          '''
        }
      }
    }

    stage('Vérification') {
      when { expression { params.DEPLOY } }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'scripts/verify.sh "$IMAGE_TAG"'
        }
      }
    }
  }

  post {
    always {
      archiveArtifacts artifacts: 'coverage.xml,frontend/coverage/lcov.info', allowEmptyArchive: true
    }
    success {
      echo "Version ${env.IMAGE_TAG} testée, analysée, publiée et déployée."
    }
    failure {
      echo 'Échec du pipeline : la version précédente reste en service (voir scripts/rollback.sh).'
    }
  }
}
