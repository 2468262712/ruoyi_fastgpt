import os
from pymongo import MongoClient
from dotenv import load_dotenv

# 加载.env.dev配置
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../.env.dev'))
MONGO_URI = os.getenv("MONGO_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME")


def get_mongo_client():
    return MongoClient(MONGO_URI) 