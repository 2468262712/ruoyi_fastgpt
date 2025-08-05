from fastapi import APIRouter, HTTPException
from config.get_mongo import get_mongo_client, DATABASE_NAME
import os

router = APIRouter()
# 这里环境变量将从 .env.dev 文件加载
IMGEST_URL = os.getenv("IMGEST_URL", "")
SHARE_URL_PREFIX = os.getenv("SHARE_URL_PREFIX", "")

@router.get("/api/links", summary="获取分享链接及对应的应用名称")
async def get_links(team_name: str = None, username: str = None):
    client = get_mongo_client()
    try:
        db = client[DATABASE_NAME]
        outlinks_collection = db.outlinks
        teams_collection = db.teams
        team_members_collection = db.team_members
        users_collection = db.users

        # 如果提供了团队名称，查询所有匹配的团队ID
        team_ids = []
        if team_name:
            print(f"正在查询团队名称: {team_name}")
            team_ids = [team["_id"] for team in teams_collection.find({"name": str(team_name)})]
            print(f"找到的团队ID列表: {team_ids}")
            if not team_ids:
                print(f"未找到名称为 '{team_name}' 的团队")
                raise HTTPException(status_code=404, detail=f"未找到名称为 '{team_name}' 的团队。")

        # 如果提供了用户名，先在users表中匹配username，获取对应的_id
        user_id = None
        if username:
            user = users_collection.find_one({"username": username})
            if not user:
                raise HTTPException(status_code=404, detail=f"未找到用户名为 '{username}' 的用户。")
            user_id = user["_id"]
            
            # 根据user_id在team_members中查找对应的teamId
            team_member_records = list(team_members_collection.find({"userId": user_id}))
            if not team_member_records:
                raise HTTPException(status_code=404, detail=f"用户 '{username}' 不属于任何团队。")
            
            # 获取用户所属的所有团队ID
            team_ids = [record["teamId"] for record in team_member_records]

        # 聚合管道，用于关联多个集合
        pipeline = [
            {
                '$addFields': {
                    'convertedAppId': { '$toObjectId': '$appId' }
                }
            },
            {
                '$lookup': {
                    'from': 'apps',
                    'localField': 'convertedAppId',
                    'foreignField': '_id',
                    'as': 'app_info'
                }
            },
            { '$unwind': '$app_info' },
            {
                # 如果提供了团队名称或用户名，筛选同一团队的分享链接
                '$match': {
                    'teamId': { '$in': team_ids } if (team_name or username) else { '$exists': True }
                }
            },
            {
                # 关联 team_members 表，获取 userId
                '$lookup': {
                    'from': 'team_members',
                    'localField': 'teamId',
                    'foreignField': 'teamId',
                    'as': 'team_member_info'
                }
            },
            { '$unwind': '$team_member_info' },
            {
                # 关联 users 表，获取 username
                '$lookup': {
                    'from': 'users',
                    'localField': 'team_member_info.userId',
                    'foreignField': '_id',
                    'as': 'user_info'
                }
            },
            { '$unwind': '$user_info' },
            {
                '$project': {
                    '_id': 0,
                    'shareId': '$shareId',
                    'App_name': '$app_info.name',
                    'App_intro': '$app_info.intro',
                    'App_avatar': {
                        '$cond': [
                            { '$regexMatch': { 'input': '$app_info.avatar', 'regex': '^/api/' } },
                            { '$concat': [IMGEST_URL, '$app_info.avatar'] },
                            ''
                        ]
                    },
                    'App_updateTime': '$app_info.updateTime',
                    'Creator_name': '$user_info.username',
                    'url': {
                        '$concat': [SHARE_URL_PREFIX, "$shareId"]
                    }
                }
            }
        ]

        results = list(outlinks_collection.aggregate(pipeline))
        if not results:
            raise HTTPException(status_code=404, detail="未找到匹配的数据。请检查 `outlinks` 和 `apps` 集合中是否存在数据，以及 `outlinks.appId` 是否能正确关联到 `apps._id`。")
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理请求时发生内部错误: {str(e)}")
    finally:
        client.close() 