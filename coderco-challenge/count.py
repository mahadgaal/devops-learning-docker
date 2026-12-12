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
