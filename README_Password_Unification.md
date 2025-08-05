# 密码处理统一方案

## 当前状态

### 1. 批量导入用户 (`batch_import_user_services`)
- **主数据库**: 使用 `PwdUtil.get_password_hash(init_password)` - 加密密码
- **MongoDB**: 使用 `init_password` - 明文密码，内部进行 `double_sha256` 加密

### 2. 新增用户 (`add_user_services`)
- **主数据库**: 使用 `page_object.password` - 明文密码
- **MongoDB**: 使用 `page_object.password` - 明文密码，内部进行 `double_sha256` 加密

### 3. 编辑用户密码 (`edit_user_services`)
- **主数据库**: 使用 `page_object.password` - 明文密码
- **MongoDB**: 使用 `page_object.password` - 明文密码，内部进行 `double_sha256` 加密

### 4. 重置用户密码 (`reset_user_services`)
- **主数据库**: 使用 `page_object.password` - 明文密码
- **MongoDB**: 使用 `page_object.password` - 明文密码，内部进行 `double_sha256` 加密

## 统一方案

**所有用户创建和更新方法都使用明文密码传递给MongoDB同步方法，让MongoDB内部进行统一的 `double_sha256` 加密处理。**

### 优势：
1. **一致性**: 所有用户创建方式都使用相同的加密算法
2. **安全性**: MongoDB中存储加密后的密码
3. **可维护性**: 加密逻辑集中在 `sync_user_to_mongodb` 方法中
4. **未来扩展**: 便于实现MongoDB系统的登录功能

## 重要说明

### `double_sha256` 方法的使用
- **必须使用**: 所有MongoDB密码存储都必须使用 `double_sha256` 加密
- **避免双重加密**: 确保传递给 `double_sha256` 的是明文密码，而不是已经加密的密码
- **统一标准**: 这是MongoDB系统的标准加密方式

## 未来MongoDB登录功能建议

### 推荐方案：使用明文密码 + `double_sha256` 加密

**理由：**
1. **安全性**: 双重SHA256加密提供足够的安全性
2. **一致性**: 与现有MongoDB存储格式完全一致
3. **简单性**: 登录时只需要对用户输入的明文密码进行相同的 `double_sha256` 加密，然后与MongoDB中存储的密码进行比对

### 登录流程示例：
```python
async def login_mongodb_system(username: str, password: str):
    """
    MongoDB系统登录
    """
    try:
        # 1. 连接MongoDB
        client = MongoClient(MONGO_URI)
        db = client[DATABASE_NAME]
        
        # 2. 查找用户
        users_collection = db["users"]
        user = users_collection.find_one({"username": username})
        
        if not user:
            return {"success": False, "message": "用户不存在"}
        
        # 3. 验证密码
        stored_password = user["password"]  # MongoDB中存储的加密密码
        input_password_hash = double_sha256(password)  # 用户输入密码的加密版本
        
        if stored_password == input_password_hash:
            return {"success": True, "message": "登录成功", "user": user}
        else:
            return {"success": False, "message": "密码错误"}
            
    except Exception as e:
        return {"success": False, "message": f"登录异常: {e}"}
```

### 配置要求：
确保 `.env.dev` 文件中包含：
```
MONGO_URI=mongodb://localhost:27017
DATABASE_NAME=ruoyi_fastapi_mongo
```

## 总结

通过统一使用明文密码传递给MongoDB同步方法，我们实现了：
- ✅ 所有用户创建方式的一致性
- ✅ MongoDB中安全的密码存储（使用 `double_sha256`）
- ✅ 为未来MongoDB登录功能做好准备
- ✅ 简化的密码处理逻辑
- ✅ 避免双重加密问题

这种方案既保证了安全性，又为未来的功能扩展提供了良好的基础。 