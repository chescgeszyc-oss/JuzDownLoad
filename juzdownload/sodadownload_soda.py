import os
import re

from JuzKit.juzWeb.autowireComponent import Service, Autowired, Repository

from JuzKit.juzWeb.controller import RequestBody, Controller, GetMapping, RequestMapping, PostMapping, ResponseBody, \
    RequestParam
from JuzKit.juzWeb.cookie import Cookie
from JuzKit.juzWeb.core import JuzResponse, FileResponse
from JuzKit.juzWeb.juzAuth import SessionManager
from tool import delete_any, pack_paths_to_bytes, delete_files, delete_directories  # 自己定义的用于删除文件与文件夹的函数
from JuzKit.juzWeb import SodaServer

web: SodaServer = SodaServer(host="127.0.0.1", port=8081)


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
        request =  web.receive()
        if request:
            cookie = request.get_headers_by_key("cookie")[0]
            if cookie:  # 如果cookie存在
                print(cookie)
                session_id = Cookie(cookie)("session_id")
                user_info = self.user_session.get_session(session_id)
                if user_info:
                    return user_info.get("username")
        return None

    def delete(self):
        request = web.receive()
        if request:
            cookie = request.get_headers_by_key("cookie")[0]
            if cookie:  # 如果cookie存在
                session_id = Cookie(cookie)("session_id")
                try:
                    self.user_session.delete_session(session_id)
                    return session_id
                except KeyError:  # 如果删除失败
                    return session_id
        return None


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
        return None

    def write(self, filename, content):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            file_path = os.path.join(full_path, filename)
            if os.path.isfile(file_path):
                return "文件已存在", 409
            else:
                with open(file_path, "wb") as f:
                    f.write(content)
                return "文件上传成功", 200
        return "请先登录", 401

    def download(self, download_list: list):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            if len(download_list) == 0:
                response = JuzResponse(code=400,headers=["content-type:application/json; charset=UTF-8"],body='{"msg": "未选择文件"}')
                return response
            elif len(download_list) == 1:
                file_path = os.path.join(full_path, download_list[0])
                if os.path.isfile(file_path):  # 如果是文件
                    response = FileResponse(url=file_path,mime_type="application/octet-stream",file_name=download_list[0])
                    return response
            # 如果是多个文件或文件夹
            file_paths = [os.path.join(full_path, name) for name in download_list]
            content:bytes = pack_paths_to_bytes(file_paths)
            response = JuzResponse(code=200,headers=["content_type:application/zip","content-disposition:filename=\"download.zip\""],body=content)
            return response
        else:
            response = JuzResponse(code=401, headers=["content-type:application/json; charset=UTF-8"],
                                   body='{"msg": "登录态失效"}')
            return response
    def delete(self, file_list: list, directory_list: list):
        username = self.auth.decode()
        if username:
            full_path = os.path.join(self.target_dir, username)
            file_paths = [os.path.join(full_path, name) for name in file_list]
            directory_paths = [os.path.join(full_path, name) for name in directory_list]
            try:
                delete_files(file_paths)
                delete_directories(directory_paths)
                return "删除成功", 200
            except Exception as e:
                print(e)
                return "系统错误", 500
        else:
            return "请重新登录", 401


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
            return "用户名不合法", 400 , None
        if len(password) < 6:
            return "密码不合法", 400, None
        if self.user_repository.verify(username, password):
            session_id = self.auth.encode({"username": username})
            cookie = Cookie(f"session_id={session_id} ; Max-Age=1800; HttpOnly; Path=/; SameSite=Lax")
            return "用户登录成功", 200, cookie
        else:
            return "用户不存在或密码错误", 401, None

    def register(self, username: str, password: str):
        pattern = r"^[a-zA-Z0-9]+$"
        result = re.fullmatch(pattern, username)  # 使用 fullmatch 进行全匹配
        if not result:
            return "用户名不合法", 400
        if len(password) < 6:
            return "密码不合法", "400 Bad Request"
        if self.user_repository.is_exists(username):
            return "用户名已存在", 409
        self.user_repository.insert(username, password)
        self.file_service.mkdir(username)
        return "用户注册成功", 200

    def logout(self):
        session_id = self.auth.delete()
        cookie = Cookie( f"session_id={session_id} ; Max-Age=0; HttpOnly; Path=/; SameSite=Lax")
        return "log out successfully", cookie

    def unregister(self):
        username = self.auth.decode()
        if username:
            session_id = self.auth.delete()
            if self.user_repository.delete(username):
                full_path = os.path.join("juzresource/public", username)
                self.file_service.clear(full_path)
                cookie = Cookie(f"session_id={session_id} ; Max-Age=0; HttpOnly; Path=/; SameSite=Lax")

                return "unregister successfully", cookie, 200
            else:
                return "fail to unregister", None, 500
        return "user does not exist", None, 400


@RequestMapping("/juzdownload")  # NOQA
@Controller  # NOQA负责静态资源的控制层
class PageController:
    juzdownload_html_response=FileResponse(url="juzresource/static/htmls/juzdownload.html")
    file_page_html_response=FileResponse(url="juzresource/static/htmls/filepage.html")
    axios_js_response = FileResponse(url="juzresource/static/js/axios.min.js")
    @Autowired  # NOQA
    def setAuthService(self, auth):
        self.auth: AuthService = auth  # NOQA

    @GetMapping({"/index","/"})
    def index(self):
        web.send(self.juzdownload_html_response)

    @GetMapping("/file")
    def file(self):
        if self.auth.decode():
            web.send(self.file_page_html_response)
        else:
            web.raise_error(401)

    @GetMapping("/axios.min.js")
    def axios(self):
        web.send(self.axios_js_response)


@RequestMapping("/juzdownload/iam")  # NOQA
@Controller  # NOQA 负责登录模块
class UserController:

    file_service = None
    missing_parameter_response = JuzResponse(code=400,headers=["content-type:application/json; charset=UTF-8"],body='{"msg": "参数缺失"}')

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
            web.send(self.missing_parameter_response)
            return
        msg, state_code, cookie = self.user_service.login(username=username, password=password) # 登录后给用户传cooKie
        json_str =  '{"msg": "%s"}' % msg
        login_response = JuzResponse(code=state_code,headers=["content-type:application/json; charset=UTF-8"],body=json_str)
        if cookie:
            login_response.add_cookie(cookie)
        web.send(login_response)

    @PostMapping("/register")
    @RequestBody  # NOQA
    def register(self, info):
        try:
            # 基础参数校验
            username = info.get("username")
            password = info.get("password")
            if (not username) or (not password):
                web.send(self.missing_parameter_response)
                return
            msg, state_code = self.user_service.register(username=username, password=password)
            json_str = '{"msg": "%s"}' % msg
            register_response = JuzResponse(code=state_code,headers=["content-type:application/json; charset=UTF-8"],body=json_str)
            web.send(register_response)
        except Exception as e:
            print(e)
    @GetMapping("/logout")
    def logout(self):
        msg, cookie = self.user_service.logout()
        json_str = '{"msg": "%s"}' % msg
        logout_response = JuzResponse(code=200,headers=["content-type:application/json; charset=UTF-8"],body=json_str)
        logout_response.add_cookie(cookie)
        web.send(logout_response)
    @PostMapping("/unregister")
    def unregister(self):
        msg, cookie, code = self.user_service.unregister()
        json_str = '{"msg": "%s"}' % msg
        unregister_response = JuzResponse(code=code,headers=["content-type:application/json; charset=UTF-8"],body=json_str)
        unregister_response.add_cookie(cookie)
        web.send(unregister_response)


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
            return None

    @RequestParam # NOQA
    @PostMapping("/upload")
    def upload(self, file: dict):
        file = file.get("file")
        if isinstance(file, dict):
            filename = file.get("filename")
            content = file.get("content")
            if filename:
                msg, code = self.file_service.write(filename, content)
                json_str = '{"msg": "%s"}' % msg
                upload_response = JuzResponse(code=code, headers=["content-type:application/json; charset=UTF-8"],body=json_str)
                web.send(upload_response)
                #web.response_json(msg={"msg": msg}, state_code=code)
                return
        web.raise_error(400)

    @RequestBody # NOQA
    @PostMapping("/download")
    def download(self, file: dict):
        common_file = file.get("file")
        directory = file.get("directory")
        if isinstance(common_file, list) and isinstance(directory, list):
            download_list = common_file + directory
            response = self.file_service.download(download_list)
            web.send(response)


    @RequestBody # NOQA
    @PostMapping("/delete")
    def delete(self, file: dict):
        common_file = file.get("file")
        directory = file.get("directory")
        if isinstance(common_file, list) and isinstance(directory, list):

            msg, code = self.file_service.delete(common_file, directory)
            json_str = '{"msg": "%s"}' % msg

            delete_response = JuzResponse(code=code, headers=["content-type:application/json; charset=UTF-8"],body=json_str)
            web.send(delete_response)
        else:
            web.raise_error(400)


web.start()
