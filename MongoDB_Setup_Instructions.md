# MongoDB 配置说明

## 问题解决

如果您在批量导入用户时遇到 MongoDB 同步错误，请按照以下步骤配置：

### 1. 创建环境配置文件

在项目根目录创建 `.env.dev` 文件，内容如下：

```
# MongoDB配置
MONGO_URI=mongodb://localhost:27017
DATABASE_NAME=your_database_name
```

### 2. 配置说明

- `MONGO_URI`: MongoDB 连接字符串
  - 本地 MongoDB: `mongodb://localhost:27017`
  - 带认证的 MongoDB: `mongodb://username:password@localhost:27017`
  - MongoDB Atlas: `mongodb+srv://username:password@cluster.mongodb.net`

- `DATABASE_NAME`: MongoDB 数据库名称
  - 例如: `ruoyi_fastapi_mongo`

### 3. 验证配置

确保 MongoDB 服务正在运行，并且可以连接到指定的数据库。

### 4. 测试连接

运行应用后，查看日志输出，应该能看到：
- "已加载环境配置文件"
- "MongoDB连接成功"
- "用户 xxx 成功同步到MongoDB"

### 5. 常见问题

1. **配置缺失错误**: 确保 `.env.dev` 文件存在且包含正确的配置
2. **连接失败**: 检查 MongoDB 服务是否运行，连接字符串是否正确
3. **权限问题**: 确保 MongoDB 用户有足够的权限操作数据库

### 6. 功能说明

批量导入用户时，系统会：
1. 将用户数据插入到主数据库（MySQL/PostgreSQL）
2. 同步将用户数据插入到 MongoDB 的以下集合：
   - `users`: 用户基本信息
   - `teams`: 团队信息
   - `team_members`: 团队成员关系

如果 MongoDB 同步失败，不会影响主数据库的操作，但会在导入结果中显示错误信息。 