import os
from socket import *
import threading
import tkinter as tk
import json
from tkinter.scrolledtext import ScrolledText
import time
import pickle
import struct
import crcmod

# 最大缓冲区大小
max_buff_size = 1024
server_gui = None
# 创建CRC校验函数
crc32_func = crcmod.mkCrcFun(0x104c11db7, initCrc=0, xorOut=0xFFFFFFFF)
# 聊天记录变量
history = None


# 数据打包函数
def pack(data):
    return struct.pack("Q", len(data)) + data + struct.pack("Q", crc32_func(data))


# 发送数据函数
def send(client_socket, data_dict):
    client_socket.send(pack(json.dumps(data_dict).encode("utf-8")))


# 接收数据函数
def recv(client_socket):
    data = b""
    surplus = struct.unpack("Q", client_socket.recv(8))[0]
    client_socket.settimeout(5)
    while surplus:
        recv_data = client_socket.recv(max_buff_size if surplus > max_buff_size else surplus)
        data += recv_data
        surplus -= len(recv_data)
    crc = struct.unpack("Q", client_socket.recv(8))[0]
    client_socket.settimeout(None)
    if crc != crc32_func(data):
        print("注意！数据有误！")
    return json.loads(data)


# 删除聊天记录文件
def delete_history():
    if os.path.exists("history.dat"):
        os.remove("history.dat")


# 加载聊天记录
def load_history():
    try:
        with open("history.dat", "rb") as file:
            return pickle.load(file)
    except FileNotFoundError:
        return {}
    except Exception as e:
        print(f"加载聊天记录时出错: {e}")
        return {}


# 保存聊天记录
def save_history():
    try:
        with open("history.dat", "wb") as file:
            pickle.dump(history, file)
    except Exception as e:
        print(f"保存聊天记录时出错: {e}")


# 获取聊天记录的键
def get_key(u1, u2):
    if u1 == "[公屏]" or u2 == "[公屏]":
        return 0, 0
    else:
        return (u1, u2) if (u2, u1) not in history else (u2, u1)


# 添加聊天记录
def append_history(sender, receiver, msg):
    key = get_key(sender, receiver) if receiver else ("", "")
    if key not in history:
        history[key] = []
    history[key].append((sender, time.strftime("%m月%d日%H:%M", time.localtime()), msg))
    save_history()


# 获取聊天记录
def get_history(sender, receiver):
    key = get_key(sender, receiver) if receiver else ("", "")
    return history.get(key, [])


class Money:
    def __init__(self, master):
        self.master = master
        self.target = None
        master.title("余额管理")
        master.geometry("250x250")
        master.resizable(width=False, height=False)

        # 用户列表
        self.user_list = tk.Listbox(master)
        self.user_list.grid(row=0, column=0, rowspan=3, columnspan=4, padx=0, pady=0, sticky="ns")

        # 输入金额文本框
        self.entry_money = tk.Entry(master)
        self.entry_money.grid(row=3, column=0, columnspan=3, padx=5, pady=5)

        # 修改按钮
        self.btn_send = tk.Button(master, text="修改", command=self.change, width=10)
        self.btn_send.grid(row=3, column=3, padx=5, pady=10)
        self.refresh()

    def change(self):
        global server_gui
        selection_index = self.user_list.curselection()
        if selection_index:
            to_speaker = selection_index[0]
            self.target, sock = server_gui.clients[to_speaker]
        server_gui.client_money[self.target] = int(self.entry_money.get())
        server_gui.print_box(f'{self.target}的余额已被修改成{int(self.entry_money.get())}元')
        self.refresh()

    def refresh(self):
        global server_gui
        self.user_list.delete(0, tk.END)
        for usr, sock in server_gui.clients:
            self.user_list.insert(tk.END, '[Name:' + usr + '] Rest:' + str(server_gui.client_money[usr]) + '元')


# 服务器GUI类
class ServerGUI:
    def __init__(self, master):
        self.master = master
        self.user = None
        self.server_running = True
        self.client_socket = None
        self.server_socket = None
        master.title("服务器启动页面")
        master.resizable(width=False, height=False)  # 禁止调整窗口大小

        # 服务器地址标签
        self.label_address = tk.Label(master, text="服务器地址:")
        self.label_address.grid(row=0, column=0, padx=10, pady=5, sticky="w")

        # 服务器地址输入框
        self.address_var = tk.StringVar(value="192.168.10.19")
        self.entry_address = tk.Entry(master, textvariable=self.address_var, fg='gray')
        self.entry_address.grid(row=0, column=1, columnspan=2, padx=10, pady=5, sticky="ew")
        self.entry_address.bind("<FocusIn>", self.clear_default_address)
        self.entry_address.bind("<FocusOut>", self.restore_default_address)

        # 端口标签
        self.label_port = tk.Label(master, text="端口:")
        self.label_port.grid(row=1, column=0, padx=10, pady=5, sticky="w")

        # 端口输入框
        self.port_var = tk.StringVar(value="8888")
        self.entry_port = tk.Entry(master, textvariable=self.port_var, fg='gray')
        self.entry_port.grid(row=1, column=1, columnspan=2, padx=10, pady=5, sticky="ew")
        self.entry_port.bind("<FocusIn>", self.clear_default_port)
        self.entry_port.bind("<FocusOut>", self.restore_default_port)

        # 启动服务器按钮
        self.btn_start_server = tk.Button(master, text="启动服务器", command=self.start_server, width=10)
        self.btn_start_server.grid(row=2, column=0, padx=10, pady=5, sticky="ew")

        # 聊天记录框
        self.textbox = ScrolledText(master)
        self.textbox.grid(row=3, columnspan=4, padx=5, pady=5, sticky="nsew")

        # 查询服务器成员按钮
        self.btn_list_members = tk.Button(master, text="查询服务器成员", command=self.list_members, width=17)
        self.btn_list_members.grid(row=2, column=1, padx=5, pady=5, sticky="ew")

        # 余额按钮
        self.btn_list_members = tk.Button(master, text="余额管理", command=self.rest_money, width=17)
        self.btn_list_members.grid(row=2, column=2, padx=5, pady=5, sticky="ew")

        # 关闭服务器按钮
        self.btn_stop_server = tk.Button(master, text="关闭服务器", command=self.stop_server, width=10)
        self.btn_stop_server.grid(row=2, column=3, padx=5, pady=5, sticky="ew")

        # 启用/禁用按钮状态
        self.btn_start_server.config(state=tk.NORMAL)  # 启用启动服务器按钮
        self.btn_stop_server.config(state=tk.DISABLED)  # 禁用关闭服务器按钮

        # 储存已连接至客户端的用户
        self.clients = []
        self.client_money = {}

    # 关闭服务器
    def stop_server(self):
        self.print_box("正在关闭服务器...")
        if self.server_socket:
            self.server_running = False  # 标记服务器已关闭
            time.sleep(1)
            self.server_socket.close()
            self.print_box("服务器已关闭")
            self.btn_start_server.config(state=tk.NORMAL)  # 启用启动服务器按钮
            self.btn_stop_server.config(state=tk.DISABLED)  # 禁用关闭服务器按钮
        else:
            self.print_box("服务器套接字不存在或已关闭")

    def rest_money(self):
        root_money = tk.Tk()
        money_gui = Money(root_money)
        root_money.mainloop()

    # 查询当前服务器成员
    def list_members(self):
        current_members = [user for user, _ in self.clients]
        if current_members:
            members_text = "\n".join(current_members)
            self.print_box("当前服务器内成员:\n" + members_text)
        else:
            self.print_box("当前服务器内无成员连接")

    # 清除默认服务器地址
    def clear_default_address(self, event):
        if self.address_var.get() == "192.168.10.19":
            self.entry_address.delete(0, tk.END)

    # 恢复默认服务器地址
    def restore_default_address(self, event):
        if not self.entry_address.get():
            self.address_var.set("192.168.10.19")

    # 清除默认端口号
    def clear_default_port(self, event):
        if self.port_var.get() == "8888":
            self.entry_port.delete(0, tk.END)

    # 恢复默认端口号
    def restore_default_port(self, event):
        if not self.entry_port.get():
            self.port_var.set("8888")

    # 向聊天框中打印消息
    def print_box(self, msg):
        self.textbox.insert(tk.END, msg + "\n")
        self.textbox.yview(tk.END)

    # 运行服务器
    def run_server(self):
        address = self.entry_address.get()
        port = int(self.entry_port.get())
        self.server_socket = socket(AF_INET, SOCK_STREAM)  # 保存服务器的socket对象
        self.server_socket.bind((address, port))
        self.server_socket.listen(5)
        self.print_box(f"正在监听端口 {port}")
        self.btn_start_server.config(state=tk.DISABLED)  # 禁用启动服务器按钮
        self.btn_stop_server.config(state=tk.NORMAL)  # 启用关闭服务器按钮
        while self.server_running:
            try:
                client_socket, addr = self.server_socket.accept()
                self.print_box(f"客户端 {addr} 已连接")
                thread = threading.Thread(target=self.handle_client, args=(client_socket,))
                thread.start()
            except Exception as e:
                self.print_box(f"已退出监听")
                break

    # 启动服务器
    def start_server(self):
        thread = threading.Thread(target=self.run_server)
        thread.start()

    # 处理客户端连接
    def handle_client(self, client_socket):
        flag_con_num = 0
        user = ""
        flag_close = 0
        while self.server_running:
            try:
                data = recv(client_socket)
                if not data:
                    break
                if flag_con_num == 0:
                    user = data["user"]
                    self.clients.append((user, client_socket))
                    self.client_money[user] = 0
                    self.print_box(f"{user} 加入了聊天室")
                    flag_con_num = 1
                    self.user = user
                    self.client_socket = client_socket
                    self.new_member(user)
                else:
                    cmd = data.get("cmd", "")
                    if cmd == "broadcast":
                        self.print_box(f"{user} 广播消息: {data['msg']}")
                        self.handle_broadcast(data)
                    elif cmd == "sendmsg":
                        self.print_box(f"{user} 发送私信给 {data['target']}: {data['msg']}")
                        self.handle_sendmsg(data)
                    elif cmd == "history":
                        self.print_box(f"{user} 请求聊天记录")
                        self.handle_history(data, client_socket)
                    elif cmd == "close":
                        self.print_box(f"{user} 请求关闭连接")
                        self.handle_close(user, client_socket)
                        flag_close = 1
                        break
                    elif cmd == "video_call":
                        self.print_box(f"{user} 请求视频通话: {data}")
                        self.handle_video_call(data)
                    elif cmd == "frame":
                        self.handle_frame(data)
                    elif cmd == "close_video":
                        self.print_box(f"{user} 关闭了视频通话: {data}")
                        self.handle_close_video(data)
                    elif cmd == "file":
                        self.print_box(f"{user} 请求发送文件: {data}")
                        self.handle_file(data)
                    elif cmd == "game":
                        self.print_box(f"{user} 发出游戏请求: {data}")
                        self.handle_file(data)
                    elif cmd == "money":
                        self.print_box(f"{user} 发出红包:{data}")
                        self.handle_money(data)

            except Exception as e:
                self.print_box(f"处理客户端数据时出错: {e}")
                break
        if flag_close == 0:
            self.handle_disconnect(user, client_socket)

    # 处理广播消息
    def handle_broadcast(self, data):
        user = data["user"]
        msg = data["msg"]
        self.broadcast(user, msg)
        append_history(user, "[公屏]", msg)

    # 处理私信消息
    def handle_sendmsg(self, data):
        user = data["user"]
        msg = data["msg"]
        target = data["target"]
        self.send_message(msg, user, target)
        append_history(user, target, msg)

    # 处理请求聊天记录
    def handle_history(self, data, client_socket):
        history_data = get_history(data["user"], data["target"])
        send(client_socket, {"cmd": "history", "target": data["target"], "data": history_data})

    # 处理关闭连接请求
    def handle_close(self, user, client_socket):
        self.print_box(f"{user} 退出了聊天室")
        self.member_out(user, client_socket)

    def handle_money(self, data):
        num = data['num']
        user = data['user']
        target = data['target']
        if self.client_money[user] >= num:
            self.client_money[user] -= num
            self.client_money[target] += num
            for usr, sock in self.clients:
                if usr == target:
                    send(sock, data)
                    break
        else:
            send(self.client_socket, {'cmd': 'money', 'num': self.client_money[user], 'warning': 1})

    # 处理视频通话请求
    def handle_video_call(self, data):
        target = data["target"]
        for usr, sock in self.clients:
            if usr == target:
                send(sock, data)
                break

    # 处理发送文件请求
    def handle_file(self, data):
        target = data["target"]
        for usr, sock in self.clients:
            if usr == target:
                send(sock, data)
                break

    # 处理视频帧数据
    def handle_frame(self, data):
        target = data["target"]
        for usr, sock in self.clients:
            if usr == target:
                try:
                    send(sock, data)
                except Exception as e:
                    self.print_box(f"发送视频帧数据时出错: {e}")

    # 处理关闭视频通话请求
    def handle_close_video(self, data):
        target = data["target"]
        for usr, sock in self.clients:
            if usr == target:
                try:
                    send(sock, data)
                except Exception as e:
                    self.print_box(f"关闭视频流出错: {e}")

    # 通知新成员加入聊天室
    def new_member(self, user):
        users = [usr for usr, sock in self.clients]
        for usr, sock in self.clients:
            send(sock, {"cmd": "join_member", "data": users})
            send(sock, {"cmd": "msg", "user": '[系统通知]', "msg": f"{user} 加入了聊天室"})

    # 广播消息给所有用户
    def broadcast(self, user, msg):
        for usr, sock in self.clients:
            send(sock, {"cmd": "broadcast", "msg": f"{msg}", "user": user})

    # 发送私信消息
    def send_message(self, msg, user, target):
        for usr, sock in self.clients:
            if usr == target or usr == user:
                send(sock, {"cmd": "sendmsg", "msg": f"(私聊) {msg}", "user": user})

    # 处理成员退出
    def member_out(self, user, client_socket):
        if (user, client_socket) in self.clients:
            self.clients.remove((user, client_socket))
        for now_user, sock in self.clients:
            send(sock, {"cmd": "out_member", "user": user})

    # 处理客户端断开连接
    def handle_disconnect(self, user, client_socket):
        if (user, client_socket) in self.clients:
            self.clients.remove((user, client_socket))
        for now_user, sock in self.clients:
            send(sock, {"cmd": "out_member", "user": user})
        self.print_box(f"{user} 断开了连接")


# 启动服务器GUI
def start_server_gui():
    global server_gui
    root = tk.Tk()
    root.geometry("600x450")
    server_gui = ServerGUI(root)
    root.mainloop()


# 主函数
if __name__ == "__main__":
    history = load_history()  # 加载聊天记录
    start_server_gui()  # 启动服务器GUI
    input("please input any key to exit!")
