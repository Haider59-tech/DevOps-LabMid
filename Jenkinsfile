pipeline {
    agent {
        label 'sp23-bcs-048-linux'
    }

    options {
        skipDefaultCheckout(true)
    }

    environment {
        RECEIVER_URL = 'http://host.docker.internal:5001/report'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Environment Check') {
            steps {
                sh '''
                    echo "JOB_NAME: ${JOB_NAME}"
                    echo "BUILD_NUMBER: ${BUILD_NUMBER}"
                    echo "NODE_NAME: ${NODE_NAME}"
                    echo "Node version: $(node --version)"
                    echo "npm version: $(npm --version)"
                    echo "Python version: $(python3 --version)"
                    echo "pip3 version: $(pip3 --version)"
                    echo "Git version: $(git --version)"
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    if ! python3 -c "import flask, requests" 2>/dev/null; then
                        pip3 install --no-cache-dir --break-system-packages flask requests || \
                        pip3 install --no-cache-dir --user flask requests || \
                        pip3 install --no-cache-dir flask requests
                    fi
                    npm ci
                '''
            }
        }

        stage('Test') {
            steps {
                script {
                    env.TEST_EXIT_CODE = sh(
                        script: 'npx jest --json --outputFile=results.json',
                        returnStatus: true
                    ).toString()
                    echo "Jest exit code: ${env.TEST_EXIT_CODE}"
                }
            }
        }

        stage('Generate Report') {
            steps {
                sh 'python3 send_report.py || true'
            }
        }

        stage('Archive Artifacts') {
            steps {
                archiveArtifacts artifacts: 'results.json, test-report.json', allowEmptyArchive: true
            }
        }

        stage('Send Report') {
            steps {
                sh '''
                    if [ ! -f test-report.json ]; then
                        echo "Warning: test-report.json not found, skipping Send Report."
                        exit 0
                    fi

                    if command -v curl >/dev/null 2>&1; then
                        curl -sS -f -w "\nHTTP Status: %{http_code}\n" \
                            -X POST "${RECEIVER_URL}" \
                            -H "Content-Type: application/json" \
                            --data-binary @test-report.json || echo "Warning: Failed to send report to ${RECEIVER_URL}"
                    else
                        python3 -c '
import json, os, sys, requests
url = os.environ["RECEIVER_URL"]
with open("test-report.json", "r", encoding="utf-8") as fh:
    payload = json.load(fh)
try:
    resp = requests.post(url, json=payload, timeout=10)
    print(f"HTTP Status: {resp.status_code}")
except Exception as exc:
    print(f"Warning: Failed to send report to {url}: {exc}", file=sys.stderr)
'
                    fi
                '''
            }
        }
    }

    post {
        always {
            script {
                if (env.TEST_EXIT_CODE != null && env.TEST_EXIT_CODE != '0') {
                    echo "Marking build as FAILURE because Jest exited with code ${env.TEST_EXIT_CODE}"
                    currentBuild.result = 'FAILURE'
                }
            }
        }
    }
}
