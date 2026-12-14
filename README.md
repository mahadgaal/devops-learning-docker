# Docker Learning





<!-- BEGIN: docker-module-notes -->

## Docker Module: Containerised Flask + Redis Visit Counter

> A hands-on project from my DevOps learning path. I containerised a Python web app, connected it to Redis with Docker Compose, moved its configuration into environment variables, and put an nginx load balancer in front of three replicas of the app.

**Tech used:** Docker · Docker Compose · Python (Flask) · Redis · nginx · WSL2 (Ubuntu) · Git & GitHub

**Jump to:** [What I built](#what-i-built) · [My approach](#my-approach) · [What I learnt](#what-i-learnt) · [Challenges and how I solved them](#challenges-and-how-i-solved-them)

### Skills this project demonstrates

| Skill | Where I used it |
|---|---|
| Writing Dockerfiles | Built a Flask image from `python:3.8-slim` with a working directory, dependencies and a start command |
| Multi-container orchestration | Ran the app, Redis and nginx together with Docker Compose |
| Container networking | Services find each other by service name (`redis`, `web`) on the Compose network |
| Persistent storage | Kept Redis data across restarts with a named volume |
| Twelve-factor configuration | Moved the Redis host and port out of the code and into environment variables |
| Horizontal scaling and load balancing | Ran 3 app replicas with `--scale` behind an nginx reverse proxy |
| Debugging and troubleshooting | Used `docker compose config`, `logs` and `ps` to find and fix real errors |
| Git and GitHub | Pushed over HTTPS with a scoped, fine-grained personal access token |

---

### What I built

A small web application that counts page visits, run entirely in containers and started with a single command. Every request to `/count` increments a counter stored in Redis, and the page shows the running total. The app has two routes: `/` returns a welcome message and `/count` returns the visit count.

It is a three-layer setup:

| Component | Technology | Role |
|---|---|---|
| Reverse proxy and load balancer | nginx | The only service published to my machine (port `5002`). Spreads incoming requests across the app replicas |
| Web application | Flask on `python:3.8-slim` | Serves `/` and `/count`. Runs as 3 replicas using `--scale web=3` |
| Data store | Redis | Holds the `visits` counter, persisted to a named volume (`redis-data`) |
| Orchestration | Docker Compose | Defines the services, network, volume and environment variables in one file |

```mermaid
flowchart LR
    B[Browser] -->|port 5002| N[nginx<br/>reverse proxy]
    N --> W1[web-1<br/>Flask]
    N --> W2[web-2<br/>Flask]
    N --> W3[web-3<br/>Flask]
    W1 --> R[(Redis)]
    W2 --> R
    W3 --> R
    R --- V[(redis-data<br/>named volume)]
```

**What it gives me:**

- **One-command startup:** the whole stack builds and runs with `docker compose up`.
- **Data that survives restarts:** the counter is not lost when containers are stopped, restarted or recreated.
- **Configuration outside the code:** the Redis host and port come from environment variables.
- **Scalability:** the number of app replicas is a flag, not a code change.

**Run it yourself:**

```bash
git clone https://github.com/mahadgaal/docker-learning.git
cd docker-learning/coderco-challenge
docker compose up --build --scale web=3
```

Then open `http://127.0.0.1:5002/count` and refresh. To see requests being spread across the replicas, run `docker compose logs web`.

#### The final configuration

These are the real files from this repo.

**`coderco-challenge/Dockerfile`**

```dockerfile
FROM python:3.8-slim 
WORKDIR /app
COPY . .
RUN pip install flask redis
EXPOSE 5002
CMD ["python", "count.py"]
```


**`coderco-challenge/count.py`**

```python
from flask import Flask
import redis
import os 


redis_host= os.environ.get ('REDIS_HOST','redis')
redis_port= int(os.getenv('REDIS_PORT', 6379))






app = Flask(__name__)
#Define the Redis client connection
r=redis.Redis( host=redis_host, port=redis_port, db=0,decode_responses=True)

#Displays a welcome message. 
@app.route('/')
def welcome():
    return "Welcome to the CoderCo Containers Challenge"

# Increments and displays a visit count stored in Redis.
@app.route('/count')
def count():
    count= r.incr('visits')
    return f'This page has been visted {count} times.'

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5002)
```


**`coderco-challenge/docker-compose.yml`**

```yaml
version: '3.8'

services:
  web:
    build: .
    expose:
      - "5002"
    depends_on:
      - redis
    environment:
      - REDIS_HOST=redis
      - REDIS_PORT=6379

  redis:
    image: "redis:latest"
    ports:
      - "6379:6379"
    volumes:
      - redis-data:/data

  nginx:
    image: nginx:latest
    ports:
      - "5002:5002"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
    depends_on:
      - web

volumes:
  redis-data:
 
```


**`coderco-challenge/nginx.conf`**

```nginx
events {}

http {
    upstream flask_app {
        server web:5002;
    }

    server {
        listen 5002;

        location / {
            proxy_pass http://flask_app;
        }
    }
}
```

---

### My approach

I built it in small steps and got each layer working before adding the next. That way, when something broke, I knew exactly which change had caused it.

**How I worked:**

- **Incrementally:** one container, then two, then configuration, then scaling.
- **Validate before running:** `docker compose config` checks a Compose file without starting anything.
- **Read the error first:** the path in a message such as `services.web.environment` points at the exact line to look at.
- **Check the logs when something will not load:** `docker compose ps -a` shows which service exited, and `docker compose logs <service>` shows why.
- **Look things up in the official docs** instead of guessing, for example Python's `os.environ` and the nginx and Compose references.

#### Step 1: Containerise the Flask app

I started with a Dockerfile so the app runs the same way on any machine: a small official Python base image, a working directory, the project files copied in, the dependencies installed at build time, and a start command.

<p align="center">
  <img src="images/02-dockerfile.png" alt="The Dockerfile for the Flask app" width="850"><br>
  <em>The Dockerfile for the Flask app</em>
</p>

#### Step 2: Add Redis with Docker Compose

A single container is not enough because the counter needs a database. Compose lets me define the app and Redis together. `depends_on` controls start order, and the app reaches Redis using the service name `redis` as its hostname, because Compose gives every service a DNS name on a shared network. At this stage the Redis host and port were still hardcoded in `count.py`.

<p align="center">
  <img src="images/01-before-hardcoded-config.png" alt="First working version: Redis host and port hardcoded, Flask and Redis running under Compose" width="850"><br>
  <em>First working version: Redis host and port hardcoded, Flask and Redis running under Compose</em>
</p>

#### Step 3: Make the data persistent

I noticed the counter kept going after I stopped and restarted the stack, even though I had never set up storage. I investigated why (see [Challenges](#challenges-and-how-i-solved-them)) and then made persistence deliberate by declaring a **named volume** for Redis's `/data` directory.

<p align="center">
  <img src="images/03-visit-counter.png" alt="Visit counter still counting after stopping and restarting the stack" width="850"><br>
  <em>Visit counter still counting after stopping and restarting the stack</em>
</p>

#### Step 4: Move configuration into environment variables

Hardcoding the Redis host and port ties the code to one environment. I changed the app to read them with `os.environ.get(...)`, using defaults so it still runs locally, and passed the real values in through an `environment:` block in `docker-compose.yml`. The same image can now run in dev, staging or production without being rebuilt.
#### Step 5: Scale the app and load balance with nginx

To run several copies of the app I added an nginx reverse proxy and started the stack with `--scale web=3`. Three replicas cannot all publish the same host port, so the `web` service only **exposes** its port inside the Compose network, and nginx is the single service published to my machine. nginx's `upstream` block points at `web:5002`, which Docker's internal DNS resolves to the replicas.

---

### What I learnt

**Containers and images**

- An image is built once from a Dockerfile, and containers are running instances of it. `COPY . .` bakes code into the image at build time, so a code change needs `docker compose up --build`.
- `Ctrl+C` **stops** containers but does not **remove** them. A stopped container keeps its filesystem, which is why old data can reappear on the next `up`.

**Compose networking**

- Every service is reachable by its service name on the Compose network, so the app connects to `redis` and nginx connects to `web`.
- `ports` publishes a container port to the host. `expose` only makes it available to other containers. This distinction is what makes scaling work.

**Persistence**

| Command | What happens to the data |
|---|---|
| `Ctrl+C`, then `docker compose up` | Kept (same containers restarted) |
| `docker compose stop` / `start` | Kept |
| `docker compose down` | Containers removed, **named volume kept**, so data survives |
| `docker compose down -v` | Volumes removed too, so the data is gone |

- The official Redis image saves snapshots to `/data` and declares it as a volume, so data can persist even when I have not configured anything. A **named volume** makes that intentional and survives `docker compose down`.

**Configuration**

- Configuration belongs in the environment, not the code. This is the [twelve-factor app](https://12factor.net/config) principle: build once, deploy anywhere, and keep secrets out of source control.
- Environment variables are always **strings**, so a port needs `int()`. `os.environ.get("NAME", default)` falls back to the default when a variable is not set.
- A hostname like `redis` only resolves inside the Compose network, so it is something Compose sets, not a universal default.

**Load balancing**

- nginx as a reverse proxy spreads requests across replicas defined in an `upstream` block.
- When a file replaces nginx's main config, it must contain an `events {}` block or nginx will not start.
- nginx resolves the `web` hostname when it starts, so after replicas change it needs a reload.

**Debugging and tooling**

- YAML is strict: indentation, colons and the space after a list dash all change the meaning of a file.
- `docker compose config` catches schema and indentation errors before anything runs.
- A service that exits shows up in `docker compose ps -a`, and `docker compose logs <service>` explains why.

**Git and GitHub**

- GitHub no longer accepts account passwords for Git over HTTPS, so I use a **personal access token**. A fine-grained token should be limited to specific repositories with only the permissions it needs.

**Commands I now use daily**

```bash
docker compose up --build --scale web=3   # build and start with 3 app replicas
docker compose config                     # validate and print the parsed config
docker compose ps -a                      # show all containers, including exited ones
docker compose logs -f web                # follow the app logs
docker compose restart nginx              # restart one service
docker compose down                       # remove containers, keep named volumes
docker compose down -v                    # remove containers AND volumes
docker volume ls                          # list volumes
```

---

### Challenges and how I solved them

#### The counter did not reset, and I had not configured any storage

I expected the visit count to start from 1 every time I restarted the stack. It kept counting. Rather than accept it, I worked out why: `Ctrl+C` stops containers without removing them, the Redis image loads its saved snapshot from `/data` on start (the logs say `DB loaded from disk`), and the image declares `VOLUME /data`, so Docker had silently created an anonymous volume. I then replaced that accident with a named volume and learned the difference between `down` and `down -v`.

#### Errors I hit and fixed

| What I saw | What it meant | How I solved it |
|---|---|---|
| `services.volumes must be a mapping` | `volumes:` was indented at the service level, so Compose read it as a service called `volumes` | Indented it under `redis:` and checked with `docker compose config` |
| `additional properties 'nginx' not allowed` | `nginx:` sat at the top level instead of under `services:` | Indented it so it sits level with `web` and `redis` |
| `services.web.environment must be a mapping` | Missing space after the dash (`-REDIS_HOST=...`), so YAML saw a string rather than a list item | Wrote `- REDIS_HOST=redis` |
| `services.web.enviroment` not allowed | A typo in the key name | Spelled it `environment` |
| Browser showed `ERR_CONNECTION_REFUSED`; logs showed `nginx: [emerg] no "events" section in configuration` | nginx crashed on start, so nothing was listening on port 5002. A custom `nginx.conf` replaces the whole main config | Added `events {}` above `http {` and restarted nginx |
| `git push` returned `403` | My fine-grained token was not scoped to this repository | Added the repo to the token with **Contents: Read and write** |

#### Running several replicas behind one port

With `--scale web=3`, three containers cannot all bind host port `5002`. I solved it by switching `web` from `ports` to `expose`, and making nginx the only published service, balancing across the replicas over the internal network.

**What the debugging taught me:** most of my problems came from small details (a space, an indent, a missing block), not from Docker concepts. Validating early, reading the exact error path and checking logs turned each one into a quick fix.

---

### What I would improve next

- Run the app with a production WSGI server such as **gunicorn** instead of Flask's development server (Flask warns about this in the logs).
- Add **health checks** and restart policies to the services.
- **Pin image versions** (for example `redis:7`) instead of `latest`.
- Stop publishing Redis's port to the host and add authentication using secrets.
- Add **GitHub Actions** with `hadolint` and `yamllint` to catch Dockerfile and YAML mistakes on every commit.

<!-- END: docker-module-notes -->
