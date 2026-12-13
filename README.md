# DevOps Lab Mid — Assignment Submission Portal & Jenkins Pipeline (CSC418 Assignment 3)

- **Roll Number:** `sp23-bcs-048`
- **GitHub Repository:** `Haider59-tech/DevOps-LabMid`

## 1. Assignment Submission Portal (Node.js / Express)

The portal exposes `POST /submit` and `GET /submissions` on port `4000`.

```bash
npm ci
npm start
```

## 2. Automated Jest Tests

Run the test suite directly or output JSON results for reporting:

```bash
npm test
npx jest --json --outputFile=results.json
```

## 3. Local Flask Report Receiver (`receiver.py`)

The Flask receiver listens on `0.0.0.0:5001` at `POST /report`, saves incoming payloads to `test-report.json`, and prints the timestamp, `overallStatus`, and test counts.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install flask requests
python3 receiver.py
```

Verify the endpoint is listening by sending a test payload or running `send_report.py`.

## 4. Generating & Sending Reports Locally (`send_report.py`)

`send_report.py` reads `results.json` from the current directory, builds `test-report.json`, and sends a `POST` request to `RECEIVER_URL` (defaulting to `http://host.docker.internal:5001/report`).

When testing outside Docker on your host machine:

```bash
source .venv/bin/activate
npx jest --json --outputFile=results.json
RECEIVER_URL=http://localhost:5001/report python3 send_report.py
```

## 5. Docker Jenkins Controller & Agent Setup (`sp23-bcs-048`)

### Create a Docker Bridge Network

```bash
docker network create sp23-bcs-048-net
```

### Start the Jenkins Controller

```bash
docker run -d \
  --name sp23-bcs-048-jenkins-controller \
  --network sp23-bcs-048-net \
  -p 8080:8080 \
  -p 50000:50000 \
  -v sp23-bcs-048-jenkins-home:/var/jenkins_home \
  jenkins/jenkins:lts
```

Retrieve the initial admin password if setting up for the first time:

```bash
docker exec sp23-bcs-048-jenkins-controller cat /var/jenkins_home/secrets/initialAdminPassword
```

### Configure and Start the Jenkins Agent (`sp23-bcs-048-linux`)

1. In Jenkins (**Manage Jenkins → Nodes → New Node**), create a permanent agent named `sp23-bcs-048-linux` with label `sp23-bcs-048-linux` and **Connect agent to controller** (WebSocket or inbound TCP).
2. Run the agent container on `sp23-bcs-048-net` with `--add-host=host.docker.internal:host-gateway` so the agent can reach the host Flask receiver on `http://host.docker.internal:5001/report`:

```bash
docker run -d \
  --name sp23-bcs-048-jenkins-agent \
  --network sp23-bcs-048-net \
  --add-host=host.docker.internal:host-gateway \
  -e JENKINS_URL=http://sp23-bcs-048-jenkins-controller:8080 \
  -e JENKINS_AGENT_NAME=sp23-bcs-048-linux \
  -e JENKINS_SECRET=<AGENT_SECRET> \
  -e JENKINS_AGENT_WORKDIR=/home/jenkins/agent \
  jenkins/inbound-agent:latest
```

3. Ensure Node.js (`node`, `npm`), Python 3 (`python3`, `pip3`), and `git` (plus `curl`) are installed inside `sp23-bcs-048-jenkins-agent` (either via a custom agent Dockerfile or `docker exec -u root sp23-bcs-048-jenkins-agent ...`).

## 6. Jenkins Pipeline Configuration

1. Keep `python3 receiver.py` running on the host machine (`0.0.0.0:5001`).
2. In Jenkins, create a **Pipeline** job (e.g., `sp23-bcs-048-devops-labmid`).
3. Under **Pipeline → Definition**, select **Pipeline script from SCM**:
   - **SCM:** Git
   - **Repository URL:** `https://github.com/Haider59-tech/DevOps-LabMid.git`
   - **Branch Specifier:** `*/main`
   - **Script Path:** `Jenkinsfile`
4. Trigger **Build Now**. The pipeline executes:
   1. `Checkout` — checks out the repository via `checkout scm`
   2. `Environment Check` — prints `JOB_NAME`, `BUILD_NUMBER`, `NODE_NAME`, and tool versions
   3. `Install Dependencies` — ensures Python `flask` & `requests` are installed and runs `npm ci`
   4. `Test` — runs `npx jest --json --outputFile=results.json` and captures `TEST_EXIT_CODE`
   5. `Generate Report` — runs `python3 send_report.py || true` to create `test-report.json`
   6. `Archive Artifacts` — archives `results.json` and `test-report.json`
   7. `Send Report` — POSTs `test-report.json` to `${RECEIVER_URL}`
   8. `post { always }` — marks the build as `FAILURE` if `TEST_EXIT_CODE != 0`
