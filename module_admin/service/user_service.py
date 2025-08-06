import io
import hashlib
import os
import pandas as pd
from datetime import datetime
from fastapi import Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Union
from config.constant import CommonConstant
from exceptions.exception import ServiceException
from module_admin.dao.user_dao import UserDao
from module_admin.entity.vo.common_vo import CrudResponseModel
from module_admin.entity.vo.post_vo import PostPageQueryModel
from module_admin.entity.vo.user_vo import (
    AddUserModel,
    CrudUserRoleModel,
    CurrentUserModel,
    DeleteUserModel,
    EditUserModel,
    ResetUserModel,
    SelectedRoleModel,
    UserDetailModel,
    UserInfoModel,
    UserModel,
    UserPageQueryModel,
    UserPostModel,
    UserProfileModel,
    UserRoleModel,
    UserRoleQueryModel,
    UserRoleResponseModel,
)
from module_admin.service.config_service import ConfigService
from module_admin.service.dept_service import DeptService
from module_admin.service.post_service import PostService
from module_admin.service.role_service import RoleService
from utils.common_util import CamelCaseUtil
from utils.excel_util import ExcelUtil
from utils.page_util import PageResponseModel
from utils.pwd_util import PwdUtil
from utils.log_util import logger
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, PyMongoError
from bson import ObjectId
from dotenv import load_dotenv

def double_sha256(password):
    """对加密密码进行两次SHA256加密"""
    first_hash = hashlib.sha256(password.encode()).hexdigest()
    second_hash = hashlib.sha256(first_hash.encode()).hexdigest()
    return second_hash

class UserService:
    """
    用户管理模块服务层
    """

    @classmethod
    async def get_user_list_services(
        cls, query_db: AsyncSession, query_object: UserPageQueryModel, data_scope_sql: str, is_page: bool = False
    ):
        """
        获取用户列表信息service
        :param query_db: orm对象
        :param query_object: 查询参数对象
        :param data_scope_sql: 数据权限对应的查询sql语句
        :param is_page: 是否开启分页
        :return: 用户列表信息对象
        """
        query_result = await UserDao.get_user_list(query_db, query_object, data_scope_sql, is_page)
        if is_page:
            user_list_result = PageResponseModel(
                **{
                    **query_result.model_dump(by_alias=True),
                    'rows': [{**row[0], 'dept': row[1]} for row in query_result.rows],
                }
            )
        else:
            user_list_result = []
            if query_result:
                user_list_result = [{**row[0], 'dept': row[1]} for row in query_result]
        return user_list_result

    @classmethod
    async def check_user_allowed_services(cls, check_user: UserModel):
        """
        校验用户是否允许操作service
        :param check_user: 用户信息
        :return: 校验结果
        """
        if check_user.admin:
            raise ServiceException(message='不允许操作超级管理员用户')
        else:
            return CrudResponseModel(is_success=True, message='校验通过')

    @classmethod
    async def check_user_data_scope_services(cls, query_db: AsyncSession, user_id: int, data_scope_sql: str):
        """
        校验用户数据权限service
        :param query_db: orm对象
        :param user_id: 用户id
        :param data_scope_sql: 数据权限对应的查询sql语句
        :return: 校验结果
        """
        users = await UserDao.get_user_list(query_db, UserPageQueryModel(userId=user_id), data_scope_sql, is_page=False)
        if users:
            return CrudResponseModel(is_success=True, message='校验通过')
        else:
            raise ServiceException(message='没有权限访问用户数据')

    @classmethod
    async def check_user_name_unique_services(cls, query_db: AsyncSession, page_object: UserModel):
        """
        校验用户名是否唯一service
        :param query_db: orm对象
        :param page_object: 用户对象
        :return: 校验结果
        """
        user_id = -1 if page_object.user_id is None else page_object.user_id
        user = await UserDao.get_user_by_info(query_db, UserModel(userName=page_object.user_name))
        if user and user.user_id != user_id:
            return CommonConstant.NOT_UNIQUE
        return CommonConstant.UNIQUE

    @classmethod
    async def check_phonenumber_unique_services(cls, query_db: AsyncSession, page_object: UserModel):
        """
        校验用户手机号是否唯一service
        :param query_db: orm对象
        :param page_object: 用户对象
        :return: 校验结果
        """
        user_id = -1 if page_object.user_id is None else page_object.user_id
        user = await UserDao.get_user_by_info(query_db, UserModel(phonenumber=page_object.phonenumber))
        if user and user.user_id != user_id:
            return CommonConstant.NOT_UNIQUE
        return CommonConstant.UNIQUE

    @classmethod
    async def check_email_unique_services(cls, query_db: AsyncSession, page_object: UserModel):
        """
        校验用户邮箱是否唯一service
        :param query_db: orm对象
        :param page_object: 用户对象
        :return: 校验结果
        """
        user_id = -1 if page_object.user_id is None else page_object.user_id
        user = await UserDao.get_user_by_info(query_db, UserModel(email=page_object.email))
        if user and user.user_id != user_id:
            return CommonConstant.NOT_UNIQUE
        return CommonConstant.UNIQUE

    @classmethod
    async def add_user_services(cls, query_db: AsyncSession, page_object: AddUserModel):
        """
        新增用户信息service
        :param query_db: orm对象
        :param page_object: 新增用户对象
        :return: 新增用户校验结果
        """
        add_user = UserModel(**page_object.model_dump(by_alias=True))
        if not await cls.check_user_name_unique_services(query_db, page_object):
            raise ServiceException(message=f'新增用户{page_object.user_name}失败，登录账号已存在')
        elif page_object.phonenumber and not await cls.check_phonenumber_unique_services(query_db, page_object):
            raise ServiceException(message=f'新增用户{page_object.user_name}失败，手机号码已存在')
        elif page_object.email and not await cls.check_email_unique_services(query_db, page_object):
            raise ServiceException(message=f'新增用户{page_object.user_name}失败，邮箱账号已存在')
        else:
            try:
                add_result = await UserDao.add_user_dao(query_db, add_user)
                user_id = add_result.user_id
                if page_object.role_ids:
                    for role in page_object.role_ids:
                        await UserDao.add_user_role_dao(query_db, UserRoleModel(userId=user_id, roleId=role))
                if page_object.post_ids:
                    for post in page_object.post_ids:
                        await UserDao.add_user_post_dao(query_db, UserPostModel(userId=user_id, postId=post))
                await query_db.commit()
                # 同步插入 MongoDB
                # 团队名称直接用dept_id

                dept_name = str(page_object.dept_id) if page_object.dept_id else "默认团队"
                try:
                    logger.info(f"MongoDB密码为: {page_object.password}")
                    await cls.sync_user_to_mongodb(
                        username=page_object.user_name,
                        password=page_object.plain_password or page_object.password,  # 优先使用明文密码
                        dept_name=dept_name
                    )
                except Exception as e:
                    logger.error(f"用户{page_object.user_name}MongoDB同步异常: {e}")
                return CrudResponseModel(is_success=True, message='新增成功')
            except Exception as e:
                await query_db.rollback()
                raise e

    @classmethod
    async def edit_user_services(cls, query_db: AsyncSession, page_object: EditUserModel, plain_password: str = None):
        """
        编辑用户信息service
        :param query_db: orm对象
        :param page_object: 编辑用户对象
        :param plain_password: 明文密码（用于MongoDB同步）
        :return: 编辑用户校验结果
        """
        edit_user = page_object.model_dump(exclude_unset=True, exclude={'admin'})
        if page_object.type != 'status' and page_object.type != 'avatar' and page_object.type != 'pwd':
            del edit_user['role_ids']
            del edit_user['post_ids']
            del edit_user['role']
        if page_object.type == 'status' or page_object.type == 'avatar' or page_object.type == 'pwd':
            del edit_user['type']
        user_info = await cls.user_detail_services(query_db, edit_user.get('user_id'))
        if user_info.data and user_info.data.user_id:
            if page_object.type != 'status' and page_object.type != 'avatar' and page_object.type != 'pwd':
                if not await cls.check_user_name_unique_services(query_db, page_object):
                    raise ServiceException(message=f'修改用户{page_object.user_name}失败，登录账号已存在')
                elif page_object.phonenumber and not await cls.check_phonenumber_unique_services(query_db, page_object):
                    raise ServiceException(message=f'修改用户{page_object.user_name}失败，手机号码已存在')
                elif page_object.email and not await cls.check_email_unique_services(query_db, page_object):
                    raise ServiceException(message=f'修改用户{page_object.user_name}失败，邮箱账号已存在')
            try:
                await UserDao.edit_user_dao(query_db, edit_user)
                if page_object.type != 'status' and page_object.type != 'avatar' and page_object.type != 'pwd':
                    await UserDao.delete_user_role_dao(query_db, UserRoleModel(userId=page_object.user_id))
                    await UserDao.delete_user_post_dao(query_db, UserPostModel(userId=page_object.user_id))
                    if page_object.role_ids:
                        for role in page_object.role_ids:
                            await UserDao.add_user_role_dao(
                                query_db, UserRoleModel(userId=page_object.user_id, roleId=role)
                            )
                    if page_object.post_ids:
                        for post in page_object.post_ids:
                            await UserDao.add_user_post_dao(
                                query_db, UserPostModel(userId=page_object.user_id, postId=post)
                            )
                await query_db.commit()
                # MongoDB同步逻辑
                try:
                    import os
                    from pymongo import MongoClient
                    from pymongo.errors import ConnectionFailure, PyMongoError
                    from bson import ObjectId
                    from datetime import datetime
                    from dotenv import load_dotenv
                    # 加载.env.dev配置
                    load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../../.env.dev'))
                    MONGO_URI = os.getenv("MONGO_URI")
                    DATABASE_NAME = os.getenv("DATABASE_NAME")
                    if not MONGO_URI or not DATABASE_NAME:
                        raise ValueError("MongoDB配置缺失")
                    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
                    db = client[DATABASE_NAME]
                    # 测试连接
                    client.admin.command('ping')
                    # 获取用户名
                    user_info = await UserDao.get_user_detail_by_id(query_db, user_id=page_object.user_id)
                    user_name = user_info.get('user_basic_info').user_name if user_info and user_info.get('user_basic_info') else None
                    if user_name:
                        if page_object.type == 'pwd':
                            # 密码更新逻辑
                            users_collection = db["users"]
                            users_collection.update_one(
                                {"username": user_name},
                                {"$set": {"password": double_sha256(plain_password or page_object.password)}}  # 优先使用明文密码
                            )
                            logger.info(f"MongoDB密码更新成功: {user_name}")
                        else:
                            # 部门更新逻辑
                            if page_object.dept_id is not None:
                                users_collection = db["users"]
                                team_members_collection = db["team_members"]
                                teams_collection = db["teams"]
                                # 查询 users 表获取 _id
                                user_doc = users_collection.find_one({"username": user_name})
                                if user_doc:
                                    user_id = user_doc["_id"]
                                    # 查询 team_members 表获取 teamId（users._id 对应 team_members.userId）
                                    team_member = team_members_collection.find_one({"userId": user_id})
                                    if team_member:
                                        team_id = team_member["teamId"]  # teamId 对应 teams._id
                                        # 更新 teams 表的 name 字段为 dept_id
                                        teams_collection.update_one(
                                            {"_id": ObjectId(team_id)},
                                            {"$set": {"name": str(page_object.dept_id)}}
                                        )
                                        logger.info(f"MongoDB部门更新成功: {user_name} -> {page_object.dept_id}")
                                    else:
                                        logger.info(f"未找到用户 {user_id} 在 team_members 中的记录")
                                else:
                                    logger.info(f"未找到用户 {user_name} 的 users 记录")
                    else:
                        logger.info("未找到用户名，无法更新MongoDB")
                except PyMongoError as e:
                    logger.info(f"MongoDB操作失败: {e}")
                except ValueError as e:
                    logger.info(f"配置错误: {e}")
                except Exception as e:
                    logger.info(f"MongoDB操作异常: {e}")
                return CrudResponseModel(is_success=True, message='更新成功')
            except Exception as e:
                await query_db.rollback()
                raise e
        else:
            raise ServiceException(message='用户不存在')

    @classmethod
    async def delete_user_services(cls, query_db: AsyncSession, page_object: DeleteUserModel):
        """
        删除用户信息service
        :param query_db: orm对象
        :param page_object: 删除用户对象
        :return: 删除用户校验结果
        """
        if page_object.user_ids:
            user_id_list = page_object.user_ids.split(',')
            try:
                for user_id in user_id_list:
                    # 获取用户信息以便获取用户名
                    user_info = await UserDao.get_user_detail_by_id(query_db, user_id=int(user_id))
                    user_name = user_info.get('user_basic_info').user_name if user_info and user_info.get('user_basic_info') else None
                    user_id_dict = dict(
                        userId=user_id, updateBy=page_object.update_by, updateTime=page_object.update_time
                    )
                    await UserDao.delete_user_role_dao(query_db, UserRoleModel(**user_id_dict))
                    await UserDao.delete_user_post_dao(query_db, UserPostModel(**user_id_dict))
                    await UserDao.delete_user_dao(query_db, UserModel(**user_id_dict))
                    # MongoDB同步删除逻辑
                    if user_name:
                        try:
                            import os
                            from pymongo import MongoClient
                            from pymongo.errors import ConnectionFailure, PyMongoError
                            from bson import ObjectId
                            from dotenv import load_dotenv
                            # 加载.env.dev配置
                            load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../.env.dev'))
                            MONGO_URI = os.getenv("MONGO_URI")
                            DATABASE_NAME = os.getenv("DATABASE_NAME")
                            if not MONGO_URI or not DATABASE_NAME:
                                raise ValueError("MongoDB配置缺失")
                            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
                            db = client[DATABASE_NAME]
                            # 测试连接
                            client.admin.command('ping')
                            # 1. 查找users表
                            users_collection = db["users"]
                            user_doc = users_collection.find_one({"username": user_name})
                            if user_doc:
                                user_id_mongo = user_doc["_id"]
                                # 2. 删除users表中的用户
                                users_collection.delete_one({"username": user_name})
                                # 3. 在team_members表中查找对应的userId字段
                                team_members_collection = db["team_members"]
                                team_member_doc = team_members_collection.find_one({"userId": user_id_mongo})
                                if team_member_doc:
                                    team_id = team_member_doc["teamId"]
                                    # 3. 删除team_members表中该用户的所有记录
                                    team_members_collection.delete_many({"userId": user_id_mongo})
                                    # 4. 检查该teamId是否还有其他成员
                                    remaining_members = team_members_collection.count_documents({"teamId": team_id})
                                    # 5. 如果没有其他成员，删除teams表中对应的_id
                                    if remaining_members == 0:
                                        teams_collection = db["teams"]
                                        teams_collection.delete_one({"_id": team_id})
                                # 6. 删除users表记录
                                users_collection.delete_one({"_id": user_id_mongo})
                                logger.info(f"成功删除MongoDB中用户 {user_name} 的相关数据")
                            else:
                                logger.info(f"MongoDB中未找到用户 {user_name}")
                        except PyMongoError as e:
                            logger.info(f"MongoDB删除操作失败: {e}")
                        except ValueError as e:
                            logger.info(f"MongoDB配置错误: {e}")
                        except Exception as e:
                            logger.info(f"MongoDB删除操作异常: {e}")
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='删除成功')
            except Exception as e:
                await query_db.rollback()
                raise e
        else:
            raise ServiceException(message='传入用户id为空')

    @classmethod
    async def user_detail_services(cls, query_db: AsyncSession, user_id: Union[int, str]):
        """
        获取用户详细信息service
        :param query_db: orm对象
        :param user_id: 用户id
        :return: 用户id对应的信息
        """
        posts = await PostService.get_post_list_services(query_db, PostPageQueryModel(**{}), is_page=False)
        roles = await RoleService.get_role_select_option_services(query_db)
        if user_id != '':
            query_user = await UserDao.get_user_detail_by_id(query_db, user_id=user_id)
            post_ids = ','.join([str(row.post_id) for row in query_user.get('user_post_info')])
            post_ids_list = [row.post_id for row in query_user.get('user_post_info')]
            role_ids = ','.join([str(row.role_id) for row in query_user.get('user_role_info')])
            role_ids_list = [row.role_id for row in query_user.get('user_role_info')]
            return UserDetailModel(
                data=UserInfoModel(
                    **CamelCaseUtil.transform_result(query_user.get('user_basic_info')),
                    postIds=post_ids,
                    roleIds=role_ids,
                    dept=CamelCaseUtil.transform_result(query_user.get('user_dept_info')),
                    role=CamelCaseUtil.transform_result(query_user.get('user_role_info')),
                ),
                postIds=post_ids_list,
                posts=posts,
                roleIds=role_ids_list,
                roles=roles,
            )
        return UserDetailModel(posts=posts, roles=roles)

    @classmethod
    async def user_profile_services(cls, query_db: AsyncSession, user_id: int):
        """
        获取用户个人详细信息service
        :param query_db: orm对象
        :param user_id: 用户id
        :return: 用户id对应的信息
        """
        query_user = await UserDao.get_user_detail_by_id(query_db, user_id=user_id)
        post_ids = ','.join([str(row.post_id) for row in query_user.get('user_post_info')])
        post_group = ','.join([row.post_name for row in query_user.get('user_post_info')])
        role_ids = ','.join([str(row.role_id) for row in query_user.get('user_role_info')])
        role_group = ','.join([row.role_name for row in query_user.get('user_role_info')])
        return UserProfileModel(
            data=UserInfoModel(
                **CamelCaseUtil.transform_result(query_user.get('user_basic_info')),
                postIds=post_ids,
                roleIds=role_ids,
                dept=CamelCaseUtil.transform_result(query_user.get('user_dept_info')),
                role=CamelCaseUtil.transform_result(query_user.get('user_role_info')),
            ),
            postGroup=post_group,
            roleGroup=role_group,
        )

    @classmethod
    async def reset_user_services(cls, query_db: AsyncSession, page_object: ResetUserModel):
        """
        重置用户密码service
        :param query_db: orm对象
        :param page_object: 重置用户对象
        :return: 重置用户校验结果
        """
        reset_user = page_object.model_dump(exclude_unset=True, exclude={'admin'})
        user_name = None # 初始化 user_name
        # --- 1. 旧密码验证逻辑 ---
        if page_object.old_password:
            # 从数据库获取用户信息（包含用户名）
            user_info = await UserDao.get_user_detail_by_id(query_db, user_id=page_object.user_id)
            # 提取用户名
            user_name = user_info.get('user_basic_info').user_name if user_info and user_info.get('user_basic_info') else None
            user = user_info.get('user_basic_info') # 再次获取 user_basic_info
            # 验证旧密码
            if not PwdUtil.verify_password(page_object.old_password, user.password):
                raise ServiceException(message='修改密码失败，旧密码错误')
            elif PwdUtil.verify_password(page_object.password, user.password):
                raise ServiceException(message='新密码不能与旧密码相同')
            else:
                del reset_user['old_password']
        # --- 2. 短信验证码逻辑 ---
        if page_object.sms_code and page_object.session_id:
            del reset_user['sms_code']
            del reset_user['session_id']
        # --- 3. 更新 MySQL 密码 ---
        try:
            reset_user['password'] = PwdUtil.get_password_hash(page_object.password)
            await UserDao.edit_user_dao(query_db, reset_user)
            # --- 确保在更新 MongoDB 前获取 user_name ---
            # 如果前面因为没有 old_password 而未获取 user_name，则在这里获取
            if not user_name:
                user_info_for_mongo = await UserDao.get_user_detail_by_id(query_db, user_id=page_object.user_id)
                user_name = user_info_for_mongo.get('user_basic_info').user_name if user_info_for_mongo and user_info_for_mongo.get('user_basic_info') else None
            await query_db.commit() # 提交 MySQL 事务
            # --- 4. 同步更新 MongoDB 密码 ---
            # MongoDB 同步逻辑保持不变，但现在 user_name 更可靠
            try:
                import os
                from pymongo import MongoClient
                from pymongo.errors import ConnectionFailure, PyMongoError
                from dotenv import load_dotenv
                # 加载.env.dev配置
                load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../../.env.dev'))
                MONGO_URI = os.getenv("MONGO_URI")
                DATABASE_NAME = os.getenv("DATABASE_NAME")
                if not MONGO_URI or not DATABASE_NAME:
                    raise ValueError("MongoDB配置缺失")
                client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
                db = client[DATABASE_NAME]
                # 测试连接
                client.admin.command('ping')
                # 获取用户名
                if not user_name:
                    user_info_for_mongo = await UserDao.get_user_detail_by_id(query_db, user_id=page_object.user_id)
                    user_name = user_info_for_mongo.get('user_basic_info').user_name if user_info_for_mongo and user_info_for_mongo.get('user_basic_info') else None
                if user_name:
                    users_collection = db["users"]
                    users_collection.update_one(
                        {"username": user_name},
                        {"$set": {"password": double_sha256(reset_user.password)}} # 传入明文密码
                    )
                    logger.info(f"MongoDB密码为: {page_object.password}")
                    logger.info(f"MongoDB密码更新成功: {user_name}")
                else:
                    logger.info("未找到用户名，无法更新MongoDB密码")
            except PyMongoError as e:
                logger.info(f"MongoDB密码更新失败: {e}")
            except ValueError as e:
                logger.info(f"配置错误: {e}")
            except Exception as e:
                logger.info(f"MongoDB操作异常: {e}")
            return CrudResponseModel(is_success=True, message='重置成功')
        except Exception as e:
            await query_db.rollback()
            raise e

    @staticmethod
    async def sync_user_to_mongodb(username: str, password: str, dept_name: str = "默认团队"):
        """
        同步用户数据到MongoDB
        :param username: 用户名
        :param password: 密码 (预期为明文)
        :param dept_name: 部门名称
        :return: 是否同步成功
        """
        try:
            # 尝试加载.env.dev配置
            env_path = os.path.join(os.path.dirname(__file__), '../../.env.dev')
            if os.path.exists(env_path):
                load_dotenv(dotenv_path=env_path)
                logger.info(f"已加载环境配置文件: {env_path}")
            else:
                logger.warning(f"环境配置文件不存在: {env_path}")
            MONGO_URI = os.getenv("MONGO_URI")
            DATABASE_NAME = os.getenv("DATABASE_NAME")
            logger.info(f"MongoDB配置: MONGO_URI={MONGO_URI}, DATABASE_NAME={DATABASE_NAME}")
            if not MONGO_URI or not DATABASE_NAME:
                logger.warning(f"MongoDB配置缺失，使用默认配置")
                MONGO_URI = "mongodb://localhost:27017"
                DATABASE_NAME = "ruoyi_fastapi_mongo"
                logger.info(f"使用默认MongoDB配置: MONGO_URI={MONGO_URI}, DATABASE_NAME={DATABASE_NAME}")
            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
            db = client[DATABASE_NAME]
            # 测试连接
            try:
                client.admin.command('ping')
                logger.info("MongoDB连接成功")
            except Exception as e:
                logger.error(f"MongoDB连接失败: {e}")
                return False
            # 检查用户是否已存在
            users_collection = db["users"]
            existing_user = users_collection.find_one({"username": username})
            if existing_user:
                logger.info(f"用户 {username} 在MongoDB中已存在，跳过同步")
                return True
            # 插入 users 表
            user_data = {
                "_id": ObjectId(),
                "status": "active",
                "username": username,
                "password": double_sha256(password), # 对明文密码进行双重SHA256
                "promotionRate": 0,
                "timezone": "Asia/Shanghai",
                "createTime": datetime.now(),
                "__v": 0
            }
            user_result = users_collection.insert_one(user_data)
            user_id = user_result.inserted_id
            # 插入 teams 表
            teams_collection = db["teams"]
            team_data = {
                "_id": ObjectId(),
                "name": dept_name,
                "avatar": "/imgs/avatar/default.svg",
                "createTime": datetime.now(),
                "__v": 0
            }
            team_result = teams_collection.insert_one(team_data)
            team_id = team_result.inserted_id
            # 插入 team_members 表
            team_members_collection = db["team_members"]
            team_members_collection.insert_one({
                "_id": ObjectId(),
                "teamId": team_id,
                "userId": user_id,
                "name": "Owner",
                "status": "active",
                "createTime": datetime.now(),
                "role": "owner",
                "avatar": "/imgs/avatar/default.svg",
                "__v": 0
            })
            logger.info(f"用户 {username} 成功同步到MongoDB")
            return True
        except PyMongoError as e:
            logger.error(f"MongoDB操作失败: {e}")
            return False
        except ValueError as e:
            logger.error(f"配置错误: {e}")
            return False
        except Exception as e:
            logger.error(f"MongoDB同步异常: {e}")
            return False
        finally:
            try:
                if 'client' in locals():
                    client.close()
            except Exception as e:
                logger.error(f"关闭MongoDB连接失败: {e}")

    @classmethod
    async def batch_import_user_services(
        cls,
        request: Request,
        query_db: AsyncSession,
        file: UploadFile,
        update_support: bool,
        current_user: CurrentUserModel,
        user_data_scope_sql: str,
        dept_data_scope_sql: str,
    ):
        """
        批量导入用户service
        :param request: Request对象
        :param query_db: orm对象
        :param file: 用户导入文件对象
        :param update_support: 用户存在时是否更新
        :param current_user: 当前用户对象
        :param user_data_scope_sql: 用户数据权限sql
        :param dept_data_scope_sql: 部门数据权限sql
        :return: 批量导入用户结果
        """
        header_dict = {
            '部门编号': 'dept_id',
            '登录名称': 'user_name',
            '用户名称': 'nick_name',
            '手机号码': 'phonenumber',
            '用户性别': 'sex',
        }
        contents = await file.read()
        df = pd.read_excel(io.BytesIO(contents))
        await file.close()
        df.rename(columns=header_dict, inplace=True)
        add_error_result = []
        count = 0
        try:
            for index, row in df.iterrows():
                count = count + 1
                if row['sex'] == '男':
                    row['sex'] = '0'
                if row['sex'] == '女':
                    row['sex'] = '1'
                if row['sex'] == '未知':
                    row['sex'] = '2'

                # *** 修改点：先获取明文初始密码 ***
                init_password_plaintext = await ConfigService.query_config_list_from_cache_services(
                    request.app.state.redis, 'sys.user.initPassword'
                )

                add_user = UserModel(
                    deptId=row['dept_id'],
                    userName=row['user_name'],
                    password=PwdUtil.get_password_hash(
                        init_password_plaintext # 使用明文密码生成 MySQL 的 bcrypt 哈希
                    ),
                    nickName=row['nick_name'],
                    email='',
                    phonenumber=str(row['phonenumber']),
                    sex=row['sex'],
                    status='0',
                    createBy=current_user.user.user_name,
                    createTime=datetime.now(),
                    updateBy=current_user.user.user_name,
                    updateTime=datetime.now(),
                )
                user_info = await UserDao.get_user_by_info(query_db, UserModel(userName=row['user_name']))
                if user_info:
                    if update_support:
                        edit_user_model = UserModel(
                            userId=user_info.user_id,
                            deptId=row['dept_id'],
                            userName=row['user_name'],
                            nickName=row['nick_name'],
                            email='',
                            phonenumber=str(row['phonenumber']),
                            sex=row['sex'],
                            status='0',
                            updateBy=current_user.user.user_name,
                            updateTime=datetime.now(),
                        )
                        edit_user_model.validate_fields()
                        await cls.check_user_allowed_services(edit_user_model)
                        if not current_user.user.admin:
                            await cls.check_user_data_scope_services(
                                query_db, edit_user_model.user_id, user_data_scope_sql
                            )
                            await DeptService.check_dept_data_scope_services(
                                query_db, edit_user_model.dept_id, dept_data_scope_sql
                            )
                        edit_user = edit_user_model.model_dump(exclude_unset=True)
                        await UserDao.edit_user_dao(query_db, edit_user)
                    else:
                        add_error_result.append(f"{count}.用户账号{row['user_name']}已存在")
                else:
                    add_user.validate_fields()
                    if not current_user.user.admin:
                        await DeptService.check_dept_data_scope_services(
                            query_db, add_user.dept_id, dept_data_scope_sql
                        )
                    await UserDao.add_user_dao(query_db, add_user)

                    dept_name = str(row['dept_id']) if row['dept_id'] else "默认团队"
                    try:
                        mongo_sync_result = await cls.sync_user_to_mongodb(
                            username=row['user_name'],
                            password=init_password_plaintext, # 传递明文密
                            dept_name=dept_name
                        )
                        if not mongo_sync_result:
                            add_error_result.append(f"{count}.用户{row['user_name']}MongoDB同步失败")
                    except Exception as e:
                        logger.error(f"用户{row['user_name']}MongoDB同步异常: {e}")
                        add_error_result.append(f"{count}.用户{row['user_name']}MongoDB同步异常: {e}")
            await query_db.commit()
            return CrudResponseModel(is_success=True, message='\n'.join(add_error_result))
        except Exception as e:
            await query_db.rollback()
            raise e

    # @staticmethod
    # async def get_user_import_template_services():
    #     """
    #     获取用户导入模板service
    #     :return: 用户导入模板excel的二进制数据
    #     """
    #     header_list = ['部门编号', '登录名称', '用户名称', '用户邮箱', '手机号码', '用户性别', '帐号状态']
    #     selector_header_list = ['用户性别', '帐号状态']
    #     option_list = [{'用户性别': ['男', '女', '未知']}, {'帐号状态': ['正常', '停用']}]
    #     binary_data = ExcelUtil.get_excel_template(
    #         header_list=header_list, selector_header_list=selector_header_list, option_list=option_list
    #     )
    #     return binary_data



    @staticmethod
    async def get_user_import_template_services():
        """
        获取用户导入模板service
        :return: 用户导入模板excel的二进制数据
        """
        header_list = ['部门编号', '登录名称', '用户名称',  '手机号码', '用户性别']
        selector_header_list = ['用户性别']
        option_list = [{'用户性别': ['男', '女', '未知']}]
        binary_data = ExcelUtil.get_excel_template(
            header_list=header_list, selector_header_list=selector_header_list, option_list=option_list
        )
        return binary_data
    @staticmethod
    async def export_user_list_services(user_list: List):
        """
        导出用户信息service
        :param user_list: 用户信息列表
        :return: 用户信息对应excel的二进制数据
        """
        # 创建一个映射字典，将英文键映射到中文键
        mapping_dict = {
            'userId': '用户编号',
            'userName': '登录名称',
            'nickName': '用户昵称',
            'deptName': '部门',
           # 'email': '邮箱地址',
            'phonenumber': '手机号码',
            'sex': '性别',
            'status': '状态',
            'createBy': '创建者',
            'createTime': '创建时间',
            'updateBy': '更新者',
            'updateTime': '更新时间',
          #  'remark': '备注',
        }
        for item in user_list:
            dept = item.get('dept')
            if dept:
                item['deptName'] = dept.get('deptName')
            else:
                item['deptName'] = ''
            if item.get('status') == '0':
                item['status'] = '正常'
            else:
                item['status'] = '停用'
            if item.get('sex') == '0':
                item['sex'] = '男'
            elif item.get('sex') == '1':
                item['sex'] = '女'
            else:
                item['sex'] = '未知'
        binary_data = ExcelUtil.export_list2excel(user_list, mapping_dict)
        return binary_data

    @classmethod
    async def get_user_role_allocated_list_services(cls, query_db: AsyncSession, page_object: UserRoleQueryModel):
        """
        根据用户id获取已分配角色列表
        :param query_db: orm对象
        :param page_object: 用户关联角色对象
        :return: 已分配角色列表
        """
        query_user = await UserDao.get_user_detail_by_id(query_db, page_object.user_id)
        post_ids = ','.join([str(row.post_id) for row in query_user.get('user_post_info')])
        role_ids = ','.join([str(row.role_id) for row in query_user.get('user_role_info')])
        user = UserInfoModel(
            **CamelCaseUtil.transform_result(query_user.get('user_basic_info')),
            postIds=post_ids,
            roleIds=role_ids,
            dept=CamelCaseUtil.transform_result(query_user.get('user_dept_info')),
            role=CamelCaseUtil.transform_result(query_user.get('user_role_info')),
        )
        query_role_list = [
            SelectedRoleModel(**row) for row in await RoleService.get_role_select_option_services(query_db)
        ]
        for model_a in query_role_list:
            for model_b in user.role:
                if model_a.role_id == model_b.role_id:
                    model_a.flag = True
        result = UserRoleResponseModel(roles=query_role_list, user=user)
        return result

    @classmethod
    async def add_user_role_services(cls, query_db: AsyncSession, page_object: CrudUserRoleModel):
        """
        新增用户关联角色信息service
        :param query_db: orm对象
        :param page_object: 新增用户关联角色对象
        :return: 新增用户关联角色校验结果
        """
        if page_object.user_id and page_object.role_ids:
            role_id_list = page_object.role_ids.split(',')
            try:
                await UserDao.delete_user_role_by_user_and_role_dao(query_db, UserRoleModel(userId=page_object.user_id))
                for role_id in role_id_list:
                    await UserDao.add_user_role_dao(query_db, UserRoleModel(userId=page_object.user_id, roleId=role_id))
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='分配成功')
            except Exception as e:
                await query_db.rollback()
                raise e
        elif page_object.user_id and not page_object.role_ids:
            try:
                await UserDao.delete_user_role_by_user_and_role_dao(query_db, UserRoleModel(userId=page_object.user_id))
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='分配成功')
            except Exception as e:
                await query_db.rollback()
                raise e
        elif page_object.user_ids and page_object.role_id:
            user_id_list = page_object.user_ids.split(',')
            try:
                for user_id in user_id_list:
                    user_role = await cls.detail_user_role_services(
                        query_db, UserRoleModel(userId=user_id, roleId=page_object.role_id)
                    )
                    if user_role:
                        continue
                    else:
                        await UserDao.add_user_role_dao(
                            query_db, UserRoleModel(userId=user_id, roleId=page_object.role_id)
                        )
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='新增成功')
            except Exception as e:
                await query_db.rollback()
                raise e
        else:
            raise ServiceException(message='不满足新增条件')

    @classmethod
    async def delete_user_role_services(cls, query_db: AsyncSession, page_object: CrudUserRoleModel):
        """
        删除用户关联角色信息service
        :param query_db: orm对象
        :param page_object: 删除用户关联角色对象
        :return: 删除用户关联角色校验结果
        """
        if (page_object.user_id and page_object.role_id) or (page_object.user_ids and page_object.role_id):
            if page_object.user_id and page_object.role_id:
                try:
                    await UserDao.delete_user_role_by_user_and_role_dao(
                        query_db, UserRoleModel(userId=page_object.user_id, roleId=page_object.role_id)
                    )
                    await query_db.commit()
                    return CrudResponseModel(is_success=True, message='删除成功')
                except Exception as e:
                    await query_db.rollback()
                    raise e
            elif page_object.user_ids and page_object.role_id:
                user_id_list = page_object.user_ids.split(',')
                try:
                    for user_id in user_id_list:
                        await UserDao.delete_user_role_by_user_and_role_dao(
                            query_db, UserRoleModel(userId=user_id, roleId=page_object.role_id)
                        )
                    await query_db.commit()
                    return CrudResponseModel(is_success=True, message='删除成功')
                except Exception as e:
                    await query_db.rollback()
                    raise e
            else:
                raise ServiceException(message='不满足删除条件')
        else:
            raise ServiceException(message='传入用户角色关联信息为空')

    @classmethod
    async def detail_user_role_services(cls, query_db: AsyncSession, page_object: UserRoleModel):
        """
        获取用户关联角色详细信息service
        :param query_db: orm对象
        :param page_object: 用户关联角色对象
        :return: 用户关联角色详细信息
        """
        user_role = await UserDao.get_user_role_detail(query_db, page_object)
        return user_role
