import os
import re
from JuzKit.juzWeb.autowireComponent import Service, Autowired, Repository

from JuzKit.juzWeb.controller import RequestBody, Controller, GetMapping, RequestMapping, PostMapping, ResponseBody, \
    RequestParam
from JuzKit.juzWeb.cookie import Cookie
from JuzKit.juzWeb.juzAuth import SessionManager
from tool import delete_any, pack_paths_to_bytes, delete_files, delete_directories  # 自己定义的用于删除文件与文件夹的函数
from JuzKit.juzWeb import JuzServer

web: JuzServer = JuzServer(host="127.0.0.1", port=8080)


@Repository  # 存储用户数据的数据库，这里简化为字典
class UserRepository:
    # 用户数据库应该具有增 删 查（判断密码是否一致） 改 存的功能
    def __init__(self):
        self.user_dict = {}

    def insert(self, username: str, password: str):
        if isinstance(username, str) and isinstance(password, str) and username not in self.user_dict:
            self.user_dict[username] = password
            return True
        return False

    def delete(self, username: str):
        if username in self.user_dict:
            del self.user_dict[username]
            return True
        return False

    def verify(self, username: str, password: str):
        if isinstance(username, str) and isinstance(password, str):
            return self.user_dict.get(username) == password
        return False

    def update_name(self, username: str, newname: str):
        if username in self.user_dict and isinstance(newname, str) and newname not in self.user_dict:
            self.user_dict[newname] = self.user_dict[username]
            del self.user_dict[username]
            return True
        return False

    def update_password(self, username: str, password: str):
        if username in self.user_dict and isinstance(password, str):
            self.user_dict[username] = password
            return True
        return False

    def is_exists(self, username):
        return username in self.user_dict


@Service  # NOQA
class AuthService:
    user_session = SessionManager()  # session认证应该放在服务层

    def encode(self, user: dict):
        return self.user_session.create_session(user)

    def decode(self):
        cookie = web.get_request_header().get("cookie")
        if cookie:  # 如果cookie存在
            session_id = Cookie(cookie)("session_id")
            user_info = self.user_session.get_session(session_id)
            if user_info:
                return user_info.get("username")

    def delete(self):
        cookie = web.get_request_header().get("cookie")
        session_id = Cookie(cookie)("session_id")
        try:
            self.user_session.delete_session(session_id)
            return session_id
        except KeyError:  # 如果删除失败
            return session_id


@Service  # NOQA 处理文件的服务
class FileService:
    target_dir = "juzresource/public"  # NOQA
    auth = None

    @Autowired  # NOQA
    def setAuthService(self, auth):
        self.auth: AuthService = auth

    def mkdir(self, username: str):
        """"获取用户名，根据用户名在public文件夹下创建用户目录"""
        full_path = os.path.join(self.target_dir, username)
        os.mkdir(full_path)

    @staticmethod
    def clear(path):  # 注销账号后删除用户所有数据，因为在注销后cookie已经被删除，所以无需也无法再次鉴权
        delete_any(path)

    def list_contents(self):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            dir_names = [n for n in os.listdir(full_path) if os.path.isdir(os.path.join(full_path, n))]
            file_names = [n for n in os.listdir(full_path) if os.path.isfile(os.path.join(full_path, n))]
            return username, file_names, dir_names
        return None,None,None

    def write(self, filename, content):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            file_path = os.path.join(full_path, filename)
            if os.path.isfile(file_path):
                return "文件已存在", "409 Conflict"
            else:
                with open(file_path, "wb") as f:
                    f.write(content)
                return "文件上传成功", "200 OK"
        return "请先登录", "401 Unauthorized"

    def download(self, download_list: list):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            if len(download_list) == 0:
                result = {"action":"response_json","parameters":{"msg":{"msg": "未选择文件"}}}
                return result
            elif len(download_list) == 1:

                file_path = os.path.join(full_path, download_list[0])
                if os.path.isfile(file_path):  # 如果是文件
                    result = {"action":"response_file","parameters":{"url":file_path,"content_type":"application/octet-stream","file_name":download_list[0]}}

                    return result
            # 如果是多个文件或文件夹
            file_paths = [os.path.join(full_path, name) for name in download_list]
            content = pack_paths_to_bytes(file_paths)
            result = {"action":"response_file_bytes","parameters":{"content":content,"content_type":"application/zip","file_name":"download.zip"}}
            return result
        else:
            result = {"action":"raise_error","parameters":{"code":401}}
            return result

    def delete(self, file_list: list, directory_list: list):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            file_paths = [os.path.join(full_path, name) for name in file_list]
            directory_paths = [os.path.join(full_path, name) for name in directory_list]
            try:
                delete_files(file_paths)
                delete_directories(directory_paths)
                return "删除成功", "200 0K"
            except Exception as e:
                print(e)
                return "系统错误", "500 Internal Server Error"
        else:
            return "请重新登录", "401 Unauthorized"


@Service  # NOQA
class UserService:
    file_service = None
    user_repository = None
    auth = None

    @Autowired  # NOQA
    def setFileService(self, file_service: FileService):
        self.file_service = file_service

    @Autowired  # NOQA
    def setUserRepository(self, user_repository):
        self.user_repository: UserRepository = user_repository

    @Autowired  # NOQA
    def setAuthService(self, auth):
        self.auth: AuthService = auth

    def login(self, username: str, password: str):
        pattern = r"^[a-zA-Z0-9]+$"
        result = re.fullmatch(pattern, username)  # 使用 fullmatch 进行全匹配
        if not result:
            return "用户名不合法", "400 Bad Request", []
        if len(password) < 6:
            return "密码不合法", "400 Bad Request", []
        if self.user_repository.verify(username, password):
            session_id = self.auth.encode({"username": username})
            cookie_head = [f"Set-Cookie:session_id={session_id} ; Max-Age=1800; HttpOnly; Path=/; SameSite=Lax"]
            return "用户登录成功", "200 OK", cookie_head
        else:
            return "用户不存在或密码错误", "401 Unauthorized", []

    def register(self, username: str, password: str):
        pattern = r"^[a-zA-Z0-9]+$"
        result = re.fullmatch(pattern, username)  # 使用 fullmatch 进行全匹配
        if not result:
            return "用户名不合法", "400 Bad Request"
        if len(password) < 6:
            return "密码不合法", "400 Bad Request"
        if self.user_repository.is_exists(username):
            return "用户名已存在", "409 Conflict"
        self.user_repository.insert(username, password)
        self.file_service.mkdir(username)
        return "用户注册成功", "200 OK"

    def logout(self):
        session_id = self.auth.delete()
        cookie_head = [
            f"Set-Cookie:session_id={session_id} ; Max-Age=0; HttpOnly; Path=/; SameSite=Lax"]  # 让浏览器删除cookie
        return "log out successfully", cookie_head

    def unregister(self):
        username = self.auth.decode()
        if username:
            session_id = self.auth.delete()
            if self.user_repository.delete(username):
                full_path = os.path.join("juzresource/public", username)
                self.file_service.clear(full_path)
                cookie_head = [
                    f"Set-Cookie:session_id={session_id} ; Max-Age=0; HttpOnly; Path=/; SameSite=Lax"]  # 让浏览器删除cookie
                return "unregister successfully", cookie_head, "200 OK"
            else:
                return "fail to unregister", [], "500 Internal Server Error"
        return "user does not exist", None, "400 Bad Request"


@RequestMapping("/juzdownload")  # NOQA
@Controller  # NOQA负责静态资源的控制层
class PageController:
    @Autowired  # NOQA
    def setAuthService(self, auth):
        self.auth: AuthService = auth  # NOQA

    @GetMapping("/index")
    def index(self):
        web.response_text_page("juzresource/static/htmls/juzdownload.html")

    @GetMapping("/file")
    def file(self):
        if self.auth.decode():
            web.response_text_page("juzresource/static/htmls/filepage.html")
        else:
            web.raise_error(401)

    @GetMapping("/axios.min.js")
    def axios(self):
        web.response_text_page("juzresource/static/js/axios.min.js")


@RequestMapping("/juzdownload/iam")  # NOQA
@Controller  # NOQA 负责登录模块
class UserController:
    file_service = None

    @Autowired  # NOQA
    def setFileService(self, file_service: FileService):
        self.file_service = file_service

    @Autowired  # NOQA
    def setUserService(self, user_service):
        self.user_service: UserService = user_service  # NOQA

    @PostMapping("/login")
    @RequestBody  # NOQA
    def login(self, info):
        # 基础参数校验
        username = info.get("username")
        password = info.get("password")
        if (not username) or (not password):
            web.response_json(msg={"msg": "参数缺失"}, state_code="400 Bad Request")
            return
        msg, state_code, cookie_head = self.user_service.login(username=username, password=password)
        web.response_json(msg={"msg": msg}, state_code=state_code, extra_response_header=cookie_head)

    @PostMapping("/register")
    @RequestBody  # NOQA
    def register(self, info):
        # 基础参数校验
        username = info.get("username")
        password = info.get("password")
        if (not username) or (not password):
            web.response_json(msg={"msg": "参数缺失"}, state_code="400 Bad Request")
            return
        msg, state_code = self.user_service.register(username=username, password=password)
        web.response_json(msg={"msg": msg}, state_code=state_code)

    @GetMapping("/logout")
    def logout(self):
        msg, cookie_head = self.user_service.logout()
        web.response_json(msg={"msg": msg}, state_code="200 OK", extra_response_header=cookie_head)

    @PostMapping("/unregister")
    def unregister(self):
        msg, cookie_head, state_code = self.user_service.unregister()
        web.response_json(msg={"msg": msg}, state_code=state_code, extra_response_header=cookie_head)


@RequestMapping("/juzdownload/file")  # NOQA
@Controller  # NOQA 负责文件的控制层
class FileController:
    @Autowired # NOQA
    def setFileService(self, file_service: FileService):
        self.file_service = file_service  # NOQA

    @ResponseBody # NOQA
    @GetMapping("/get-content")
    def get_content(self):  # 获取用户包含文件内容的api
        username, file_names, dir_names = self.file_service.list_contents()
        if username:
            return {"username": username, "file": file_names, "directory": dir_names}
        else:
            web.raise_error(401)

    @RequestParam # NOQA
    @PostMapping("/upload")
    def upload(self, file: dict):
        file = file.get("file")
        if isinstance(file, dict):
            filename = file.get("filename")
            content = file.get("content")
            if filename:
                msg, state_code = self.file_service.write(filename, content)
                web.response_json(msg={"msg": msg}, state_code=state_code)
                return
        web.raise_error(400)

    @RequestBody # NOQA
    @PostMapping("/download")
    def download(self, file: dict):
        common_file = file.get("file")
        directory = file.get("directory")
        if isinstance(common_file, list) and isinstance(directory, list):
            download_list = common_file + directory
            result = self.file_service.download(download_list)
            function_name = result.get("action")
            parameters = result.get("parameters")
            func = getattr(web, function_name)
            func(**parameters)
    @RequestBody # NOQA
    @PostMapping("/delete")
    def delete(self, file: dict):
        common_file = file.get("file")
        directory = file.get("directory")
        if isinstance(common_file, list) and isinstance(directory, list):

            msg, state_code = self.file_service.delete(common_file, directory)
            web.response_json(msg={"msg": msg}, state_code=state_code)
        else:
            web.raise_error(400)


web.start()
