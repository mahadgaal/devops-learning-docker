# Docker Learning




<!-- BEGIN: docker-module-notes -->

## Docker Module: Containerised Flask + Redis Visit Counter

> A hands-on project from my DevOps learning path. I containerised a Python web app, connected it to Redis with Docker Compose, moved its configuration into environment variables, and put an nginx load balancer in front of three replicas of the app.

**Tech used:** Docker · Docker Compose · Python (Flask) · Redis · nginx · WSL2 (Ubuntu) · Git & GitHub

### Skills this project demonstrates

| Skill | How I used it |
|---|---|
| Writing Dockerfiles | Built a Flask image from `python:3.8-slim` with a working directory, dependencies and a start command |
| Multi-container orchestration | Ran the app, Redis and nginx together with Docker Compose |
| Container networking | Services find each other by service name (`redis`, `web`) on the Compose network |
| Persistent storage | Kept Redis data across restarts with a named volume |
| Twelve-factor configuration | Moved Redis host and port out of the code and into environment variables |
| Horizontal scaling and load balancing | Ran 3 app replicas with `--scale` behind an nginx reverse proxy |
| Debugging and troubleshooting | Used `docker compose config`, `logs` and `ps` to find and fix real errors |
| Git and GitHub | Pushed over HTTPS with a scoped, fine-grained personal access token |

### Architecture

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

Only nginx publishes a port to my machine. The Flask replicas and Redis are reachable only on the internal Compose network.

### How to run it

```bash
git clone https://github.com/mahadgaal/docker-learning.git
cd docker-learning/coderco-challenge
docker compose up --build --scale web=3
```

Then open `http://127.0.0.1:5002/count` and refresh. Each visit increments a counter stored in Redis.

To see requests being spread across the replicas:

```bash
docker compose logs web
```

---

## How the project evolved

### Step 1: Containerise the Flask app

The app has two routes: `/` returns a welcome message and `/count` increments a `visits` key in Redis and shows the total. I wrote a Dockerfile so it runs the same way on any machine.

<p align="center">
  <img src="images/02-dockerfile.png" alt="The Dockerfile for the Flask app" width="850"><br>
  <em>The Dockerfile for the Flask app</em>
</p>


**`coderco-challenge/Dockerfile`**

```dockerfile
FROM python:3.8-slim 
WORKDIR /app
COPY . .
RUN pip install flask redis
EXPOSE 5002
CMD ["python", "count.py"]
```

What each line does:

- `FROM python:3.8-slim` starts from a small official Python image.
- `WORKDIR /app` sets the folder inside the container where commands run.
- `COPY . .` copies the project into the image.
- `RUN pip install flask redis` installs the dependencies at build time.
- `EXPOSE 5002` documents the port the app listens on.
- `CMD ["python", "count.py"]` is the command the container runs on start.

### Step 2: Add Redis with Docker Compose

A single container is not enough here, because the counter needs a database. Compose lets me define the app and Redis together and start both with one command. `depends_on` controls start order, and the app reaches Redis simply by using the service name `redis` as the hostname, because Compose gives every service a DNS name on a shared network.

At this stage the Redis host and port were still hardcoded in `count.py`:

<p align="center">
  <img src="images/01-before-hardcoded-config.png" alt="First working version: Redis host and port hardcoded, Flask and Redis running under Compose" width="850"><br>
  <em>First working version: Redis host and port hardcoded, Flask and Redis running under Compose</em>
</p>

### Step 3: Understand data persistence

After stopping and restarting the stack, the visit count carried on instead of resetting to 1, even though I had never configured storage. I investigated why, and found three things working together:

1. `Ctrl+C` **stops** containers but does not **remove** them, so the old Redis container and its filesystem were simply restarted.
2. The official Redis image saves snapshots to `/data` and writes a final one on clean shutdown. The startup logs even say `DB loaded from disk`.
3. The Redis image declares `VOLUME /data`, so Docker silently created an **anonymous volume** for it.

To make persistence deliberate instead of accidental, I declared a **named volume** (`redis-data:/data`).

| Command | What happens to the count |
|---|---|
| `Ctrl+C`, then `docker compose up` | Kept (same containers restarted) |
| `docker compose stop` / `start` | Kept |
| `docker compose down` | Containers removed, **named volume kept**, so data survives |
| `docker compose down -v` | Volumes removed too, so the count resets |

<p align="center">
  <img src="images/03-visit-counter.png" alt="Visit counter still counting after stopping and restarting the stack" width="850"><br>
  <em>Visit counter still counting after stopping and restarting the stack</em>
</p>

### Step 4: Move configuration into environment variables

Hardcoding `host='redis'` and `port=6379` ties the code to one environment. I changed the app to read them from environment variables, with sensible defaults, and passed the values in from `docker-compose.yml`. The same image can now run in dev, staging or production without being rebuilt, and secrets such as a future Redis password would stay out of the codebase.

Things I had to get right:

- Environment variables are always **strings**, so the port needs converting with `int()`.
- `os.environ.get("NAME", default)` returns the default when the variable is not set, which keeps local runs working.
- `redis` as a hostname only resolves *inside* the Compose network, which is why it is a value set in Compose and not a universal default.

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

### Step 5: Scale the app and load balance with nginx

To run several copies of the app, I added an nginx reverse proxy and used `docker compose up --scale web=3`. Key lessons:

- **`ports` vs `expose`:** three replicas cannot all bind the same host port, so `web` uses `expose` (internal only) and only nginx publishes `5002` to the host.
- **Service-name DNS:** nginx's `upstream` points at `web:5002`, and Docker's DNS returns all three replica addresses.
- **Replacing nginx's main config** means the file must contain an `events {}` block, otherwise nginx refuses to start.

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

---

## Troubleshooting log

Real errors I hit while building this, and what each one taught me.

| Error | Cause | Fix |
|---|---|---|
| `services.volumes must be a mapping` | `volumes:` was indented at the service level, so Compose read it as a service named `volumes` | Indent it under `redis:` |
| `additional properties 'nginx' not allowed` | `nginx:` sat at the top level instead of under `services:` | Indent the service so it is level with `web` and `redis` |
| `services.web.environment must be a mapping` | Missing space after the dash (`-REDIS_HOST=...`), so YAML saw a string and not a list item | Write `- REDIS_HOST=redis` |
| `services.web.enviroment` not allowed | Typo in the key name | Spell it `environment` |
| `nginx: [emerg] no "events" section in configuration` | A custom `nginx.conf` replaces the whole main config | Add `events {}` above `http {` |
| `403` when running `git push` | Fine-grained token was not scoped to this repository | Add the repo to the token with **Contents: Read and write** |

Habits this built:

- Run `docker compose config` to validate a file **before** `up`.
- Read the key path in an error message first (for example `services.web.environment`).
- When something will not load, check `docker compose ps -a` for an `Exited` service, then `docker compose logs <service>`.

## Useful commands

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

## What I would improve for production

- Run the app with a production WSGI server such as **gunicorn** instead of Flask's development server (Flask warns about this in the logs).
- Add **health checks** and restart policies to the services.
- **Pin image versions** (for example `redis:7`) instead of `latest`.
- Stop publishing Redis's port to the host, and add authentication with secrets.
- Reload nginx when replicas change, since it resolves `web` at startup.
- Add **GitHub Actions** with `hadolint` and `yamllint` to catch Dockerfile and YAML mistakes on every commit.

<!-- END: docker-module-notes -->
