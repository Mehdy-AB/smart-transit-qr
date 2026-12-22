// Smart Transit CI/CD pipeline (Jenkins running on Windows).
// Checkout -> Build -> Test -> Build Docker Images -> Tag Images -> Push Images -> Deploy
//
// Jenkins credentials needed (Manage Jenkins -> Credentials):
//   dockerhub-creds : "Username with password" (Docker Hub user + access token)
//   kubeconfig      : "Secret file" (kubeconfig that can reach the Minikube cluster)

pipeline {
    agent any

    triggers {
        // Checks GitHub every 2 minutes and runs on new commits to main.
        // If a GitHub webhook is configured (see README), builds start instantly instead.
        pollSCM('H/2 * * * *')
    }

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }

    environment {
        SERVICES = 'booking-service validation-service'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHORT = bat(script: '@git rev-parse --short HEAD', returnStdout: true).trim()
                    echo "Building commit ${env.GIT_SHORT}"
                }
            }
        }

        stage('Build') {
            steps {
                bat '''
                    python -m venv .venv
                    .venv\\Scripts\\python -m pip install --upgrade pip -q
                    .venv\\Scripts\\pip install -q -r booking-service\\requirements-dev.txt -r validation-service\\requirements-dev.txt
                '''
            }
        }

        stage('Test') {
            steps {
                bat 'if not exist reports mkdir reports'
                // A failing test exits non-zero: the pipeline stops here and Deploy never runs.
                bat 'cd booking-service && ..\\.venv\\Scripts\\python -m pytest -v --junitxml=..\\reports\\booking-tests.xml'
                bat 'cd validation-service && ..\\.venv\\Scripts\\python -m pytest -v --junitxml=..\\reports\\validation-tests.xml'
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/*.xml'
                }
            }
        }

        stage('Build Docker Images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS')]) {
                    bat 'docker build -t %DOCKER_USER%/transit-booking-service:%GIT_SHORT% booking-service'
                    bat 'docker build -t %DOCKER_USER%/transit-validation-service:%GIT_SHORT% validation-service'
                }
            }
        }

        stage('Tag Images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS')]) {
                    // Version tag = Git commit; "latest" is only an extra convenience tag
                    bat 'docker tag %DOCKER_USER%/transit-booking-service:%GIT_SHORT% %DOCKER_USER%/transit-booking-service:latest'
                    bat 'docker tag %DOCKER_USER%/transit-validation-service:%GIT_SHORT% %DOCKER_USER%/transit-validation-service:latest'
                    bat 'docker tag %DOCKER_USER%/transit-booking-service:%GIT_SHORT% %DOCKER_USER%/transit-booking-service:build-%BUILD_NUMBER%'
                    bat 'docker tag %DOCKER_USER%/transit-validation-service:%GIT_SHORT% %DOCKER_USER%/transit-validation-service:build-%BUILD_NUMBER%'
                }
            }
        }

        stage('Push Images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS')]) {
                    bat '@echo %DOCKER_PASS%| docker login -u %DOCKER_USER% --password-stdin'
                    bat 'docker push --all-tags %DOCKER_USER%/transit-booking-service'
                    bat 'docker push --all-tags %DOCKER_USER%/transit-validation-service'
                }
            }
            post {
                always { bat 'docker logout' }
            }
        }

        stage('Deploy') {
            steps {
                withCredentials([
                    usernamePassword(credentialsId: 'dockerhub-creds', usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS'),
                    file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')
                ]) {
                    powershell '.\\scripts\\deploy.ps1 -DockerUser $env:DOCKER_USER -Tag $env:GIT_SHORT'
                }
            }
        }
    }

    post {
        success { echo "Deployed version ${env.GIT_SHORT} to Kubernetes." }
        failure { echo 'Pipeline failed: nothing was deployed after the failing stage.' }
    }
}
