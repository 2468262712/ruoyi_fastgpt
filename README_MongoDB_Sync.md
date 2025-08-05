# MongoDB 同步功能说明

## 概述

本项目支持将用户数据同步到MongoDB数据库中，包括批量导入用户时的自动同步功能。

## 配置要求

### 1. 环境变量配置

在 `.env.dev` 文件中添加以下配置：

```env
# MongoDB配置
MONGO_URI=mongodb://localhost:27017
DATABASE_NAME=your_database_name
```

### 2. 依赖包

确保已安装以下Python包：

```bash
pip install pymongo python-dotenv
```

## 功能特性

### 1. 自动同步

- **单个用户添加**：在 `add_user_services` 方法中自动同步到MongoDB
- **批量用户导入**：在 `batch_import_user_services` 方法中自动同步到MongoDB

### 2. 数据同步内容

同步到MongoDB的数据包括：

#### users 集合
```json
{
  "_id": ObjectId(),
  "status": "active",
  "username": "用户名",
  "password": "加密后的密码",
  "promotionRate": 0,
  "timezone": "Asia/Shanghai",
  "createTime": "创建时间",
  "__v": 0
}
```

#### teams 集合
```json
{
  "_id": ObjectId(),
  "name": "团队名称（使用部门dept_id）",
  "avatar": "/imgs/avatar/default.svg",
  "createTime": "创建时间",
  "__v": 0
}
```

#### team_members 集合
```json
{
  "_id": ObjectId(),
  "teamId": "团队ID",
  "userId": "用户ID",
  "name": "Owner",
  "status": "active",
  "createTime": "创建时间",
  "role": "owner",
  "avatar": "/imgs/avatar/default.svg",
  "__v": 0
}
```

## 团队名称处理策略

### 团队名称来源
- **新增用户**: 直接用用户的 `dept_id` 作为团队名称（字符串）
- **批量导入**: 直接用Excel中的 `dept_id` 作为团队名称（字符串）
- **默认值**: 如果无法获取 `dept_id`，则使用 "默认团队"

### 优势
- **唯一性**: 每个部门唯一对应一个团队
- **一致性**: 同一部门下的用户会被分配到同一个团队
- **可扩展性**: 支持复杂的组织架构，便于后续功能扩展

## 使用方法

### 1. 批量导入用户

```python
# 调用批量导入服务
result = await UserService.batch_import_user_services(
    request=request,
    query_db=db_session,
    file=upload_file,
    update_support=True,
    current_user=current_user,
    user_data_scope_sql="",
    dept_data_scope_sql=""
)
```

### 2. 单个用户添加

```python
# 调用单个用户添加服务
result = await UserService.add_user_services(
    query_db=db_session,
    page_object=user_data
)
```

## 错误处理

### 1. 同步失败处理

- MongoDB连接失败时会记录错误日志
- 配置缺失时会记录错误日志
- 用户已存在时会跳过同步
- 同步失败不会影响主数据库操作

### 2. 日志记录

所有MongoDB操作都会记录到日志中：

- 成功同步：`用户 {username} 成功同步到MongoDB`
- 用户已存在：`用户 {username} 在MongoDB中已存在，跳过同步`
- 操作失败：`MongoDB操作失败: {error}`
- 配置错误：`配置错误: {error}`

## 注意事项

1. **事务处理**：MongoDB同步失败不会回滚主数据库的事务
2. **连接管理**：自动管理MongoDB连接，确保连接正确关闭
3. **重复检查**：避免重复插入相同用户
4. **错误隔离**：MongoDB错误不会影响主业务流程

## 扩展功能

### 1. 自定义团队名称

可以根据部门信息设置团队名称：

```python
# 获取部门信息
dept_info = await DeptService.get_dept_detail_services(query_db, dept_id)
dept_name = dept_info.dept_name if dept_info else "默认团队"

# 同步到MongoDB
await UserService.sync_user_to_mongodb(
    username=username,
    password=password,
    dept_name=dept_name
)
```

### 2. 批量同步优化

对于大量数据导入，可以考虑：

1. 使用批量插入操作
2. 异步处理MongoDB同步
3. 添加重试机制
4. 实现同步状态跟踪

## 故障排除

### 1. 连接问题

检查MongoDB服务是否正常运行：
```bash
# 检查MongoDB状态
mongo --eval "db.adminCommand('ping')"
```

### 2. 配置问题

检查环境变量是否正确设置：
```python
import os
print(f"MONGO_URI: {os.getenv('MONGO_URI')}")
print(f"DATABASE_NAME: {os.getenv('DATABASE_NAME')}")
```

### 3. 权限问题

确保MongoDB用户有适当的读写权限。

## 性能优化建议

1. **连接池**：使用MongoDB连接池提高性能
2. **批量操作**：对于大量数据，使用批量插入
3. **异步处理**：将MongoDB同步放在后台任务中处理
4. **监控**：添加MongoDB操作性能监控 

## 密码处理策略

为了确保 MongoDB 中的密码格式一致，系统采用了以下策略：

### 密码格式统一
- **MongoDB 密码格式**: 使用 `double_sha256` 加密的密码
- **若依系统密码格式**: 使用 `PwdUtil.get_password_hash` 加密的密码

### 密码传递流程
1. **新增用户** (`add_user_services`):
   - 前端传递明文密码到 `AddUserModel.password`
   - 控制器保存明文密码到 `AddUserModel.plain_password`
   - 控制器加密密码到 `AddUserModel.password` (用于若依系统)
   - 服务层使用 `plain_password` 调用 `sync_user_to_mongodb`
   - `sync_user_to_mongodb`