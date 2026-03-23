import base64
import hashlib
import sys
from socket import *
from tkinter import messagebox
import tkinter.filedialog
import numpy as np
import threading
import json
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
import struct
import cv2
import time
import os
import crcmod
import pygame
from pygame.locals import *
from collections import Counter
import select

# 创建CRC校验函数
crc32_func = crcmod.mkCrcFun(0x104c11db7, initCrc=0, xorOut=0xFFFFFFFF)
# 定义常量和全局变量
max_buff_size = 1024
login_gui = None
chat_gui = None
to_speaker = None
target = None
close_video = 0
filename = None
user_address = None
user_port = None
BUFSIZE = 1024
img_board = pygame.image.load('./images/chess_board.png')
img_bchess = pygame.image.load('./images/black_chess.png')
img_wchess = pygame.image.load('./images/white_chess.png')
white = (255, 255, 255)
black = (0, 0, 0)
msg = []
chess_board = [[]]
chess_exist = [[0 for i in range(10)] for j in range(10)]
black_chess, white_chess = [], []
chess_kind = 1
wcx, wcy, bcx, bcy = [], [], [], []
screen = None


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


# 客户端处理函数
def client_handle(client_socket, username):
    global chat_gui
    root = tk.Tk()
    chat_gui = UserChat(root, client_socket, username)
    chat_gui.start()


# 用户登录类
class UserLogin:
    def __init__(self, master):
        self.master = master
        master.title("用户登录")
        master.geometry("300x150")
        master.resizable(width=False, height=False)

        # 默认服务器地址和端口号
        default_server_address = "192.168.10.19"
        default_port = "8888"

        # 用户名输入框
        self.label_username = tk.Label(master, text="用户名:")
        self.label_username.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        self.entry_username = tk.Entry(master)
        self.entry_username.grid(row=0, column=1, padx=10, pady=5, sticky="ew")

        # 服务器地址输入框
        self.label_server_address = tk.Label(master, text="服务器地址:")
        self.label_server_address.grid(row=1, column=0, padx=10, pady=5, sticky="w")
        self.server_address_var = tk.StringVar(value=default_server_address)
        self.entry_server_address = tk.Entry(master, textvariable=self.server_address_var, fg='gray')
        self.entry_server_address.grid(row=1, column=1, padx=10, pady=5, sticky="ew")

        # 端口号输入框
        self.label_port = tk.Label(master, text="端口号:")
        self.label_port.grid(row=2, column=0, padx=10, pady=5, sticky="w")
        self.port_var = tk.StringVar(value=default_port)
        self.entry_port = tk.Entry(master, textvariable=self.port_var, fg='gray')
        self.entry_port.grid(row=2, column=1, padx=10, pady=5, sticky="ew")

        # 登录按钮
        self.btn_login = tk.Button(master, text="登录", command=self.login)
        self.btn_login.grid(row=3, columnspan=2, padx=10, pady=10)

    def client_connect(self, username):
        global user_address, user_port
        user_address = self.entry_server_address.get()
        user_port = int(self.entry_port.get())
        client_socket = socket(AF_INET, SOCK_STREAM)
        client_socket.connect((user_address, user_port))

        send(client_socket, {"user": username})
        self.master.destroy()
        client_handle(client_socket, username)

    def login(self):
        username = self.entry_username.get()
        self.client_connect(username)


class Money:
    def __init__(self, master, client_socket, user):
        self.master = master
        self.user = user
        self.client_socket = client_socket
        master.title("请输入金额(仅限正整数)")
        master.geometry("250x50")
        master.resizable(width=False, height=False)

        # 输入金额文本框
        self.entry_money = tk.Entry(master)
        self.entry_money.grid(row=0, column=0, columnspan=3, padx=5, pady=5)

        # 发送按钮
        self.btn_send = tk.Button(master, text="发送", command=self.send, width=10)
        self.btn_send.grid(row=0, column=3, padx=5, pady=10)

    def send(self):
        global target
        money_num = int(self.entry_money.get())
        send(self.client_socket, {'cmd': 'money', 'num': money_num, "target": target, 'user': self.user, 'warning': 0})

    def destroy(self):
        self.master.destroy()


# 用户聊天类
class UserChat:
    def __init__(self, master, client_socket, username):
        master.protocol("WM_DELETE_WINDOW", self.destroy)
        local_ip, local_port = client_socket.getsockname()
        self.port = local_port
        self.ip = local_ip
        self.master = master
        self.user = username
        self.video_window = None
        self.users = {"[公屏]": True, }
        self.client_socket = client_socket
        master.title("聊天窗口")
        master.geometry("800x450")
        master.resizable(width=False, height=False)

        # 在线用户列表标签
        self.user_list_label = tk.Label(master, text="用户列表")
        self.user_list_label.grid(row=0, column=0, columnspan=2, padx=5, pady=5)

        # 在线用户列表
        self.user_list = tk.Listbox(master)
        self.user_list.grid(row=1, column=0, rowspan=3, columnspan=2, padx=0, pady=0, sticky="ns")

        # 发送消息文本框
        self.entry_message = tk.Entry(master)
        self.entry_message.grid(row=5, column=2, columnspan=4, padx=5, pady=5, sticky="swe")

        # 发送按钮
        self.btn_send = tk.Button(master, text="发送", command=self.send_message, width=10)
        self.btn_send.grid(row=5, column=6, padx=5, pady=10, sticky="we")

        # 视频通话按钮
        self.btn_video_call = tk.Button(master, text="视频通话", command=self.request_video, width=10)
        self.btn_video_call.grid(row=5, column=0, padx=5, pady=10, sticky="we")

        # 文件传输按钮
        self.btn_file_transfer = tk.Button(master, text="文件传输", command=self.send_file, width=10)
        self.btn_file_transfer.grid(row=5, column=1, padx=5, pady=10, sticky="we")

        # 小游戏按钮
        self.btn_file_transfer = tk.Button(master, text="小游戏", command=self.game, width=10)
        self.btn_file_transfer.grid(row=6, column=0, padx=5, pady=10, sticky="we")

        # 红包按钮
        self.btn_file_transfer = tk.Button(master, text="发红包", command=self.money, width=10)
        self.btn_file_transfer.grid(row=6, column=1, padx=5, pady=10, sticky="we")

        # 聊天记录文本框
        self.chat_text = ScrolledText(master, wrap=tk.WORD)
        self.chat_text.grid(row=0, column=2, rowspan=5, columnspan=5, padx=5, pady=5, sticky="nsew")

        # 当前用户名标签
        self.label_current_user = tk.Label(master, text=f"当前用户名: {self.user}")
        self.label_current_user.grid(row=4, column=0, columnspan=2, padx=5, pady=5, sticky="ns")

        self.user_list.bind("<<ListboxSelect>>", user_list_select)
        threading.Thread(target=self.recv_message).start()

    # 刷新用户列表
    def refresh_user_list(self):
        self.user_list.delete(0, tk.END)
        for user in self.users.keys():
            if user == self.user:
                self.user_list.insert(tk.END, user + '[myself]')
            else:
                self.user_list.insert(tk.END, user)

    # 接收消息
    def recv_message(self):
        global close_video, user_address, filename
        while True:
            data = recv(self.client_socket)
            if data["cmd"] == "join_member":
                for user in ["[公屏]"] + data["data"]:
                    self.users[user] = True
                self.refresh_user_list()
            elif data["cmd"] == "out_member":
                print(self.users)
                print(data["user"])
                del self.users[data["user"]]
                self.refresh_user_list()
            elif data["cmd"] == 'broadcast':
                if target == '[公屏]':
                    self.chat_text.insert("end",
                                          f"{data['user']} - {time.strftime('%m月%d日%H:%M', time.localtime())}\n")
                    self.chat_text.insert("end", f"{data['msg']}\n\n", "text")
            elif data["cmd"] in {"msg", "sendmsg"}:
                self.chat_text.insert("end", f"{data['user']} - {time.strftime('%m月%d日%H:%M', time.localtime())}\n")
                self.chat_text.insert("end", f"{data['msg']}\n\n", "text")
            elif data["cmd"] == "history":
                self.chat_text.delete(1.0, tk.END)
                for entry in data["data"]:
                    self.chat_text.insert("end", f"{entry[0]} - {entry[1]}\n{entry[2]}\n\n", "text")
            elif data["cmd"] == "video_call":
                if data["response"] == "accept":
                    video(self.client_socket, data["target"], data["user"])
                elif data["response"] == "":
                    response = messagebox.askyesno("视频通话请求", f"{data['user']} 正在向您发起视频通话，是否接受？")
                    if response:
                        video(self.client_socket, data["target"], data["user"])
                        send(self.client_socket,
                             {"cmd": "video_call", "response": "accept", "target": data["user"], "user": self.user})
                    else:
                        send(self.client_socket,
                             {"cmd": "video_call", "response": "reject", "target": data["user"], "user": self.user})
            elif data["cmd"] == "frame":
                if close_video:
                    continue
                frame_data = base64.b16decode(data['frame'])
                frame = np.frombuffer(frame_data, dtype=np.uint8)
                frame = cv2.imdecode(frame, cv2.IMREAD_COLOR)
                if frame is not None:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    cv2.imshow(f'video;target={data["user"]};user={self.user}    [press "q" to exit]', frame)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        close_video = 1
                        send(self.client_socket, {'target': data['user'], 'cmd': 'close_video'})
                        cv2.destroyAllWindows()
            elif data["cmd"] == "close_video":
                close_video = 1
                cv2.destroyAllWindows()
            elif data["cmd"] == "file":
                if data["response"] == "accept":
                    file_client(data)
                elif data["response"] == "":
                    response = messagebox.askyesno("文件传输请求", f"{data['user']} 想向您传输文件，是否接受？")
                    if response:
                        send(self.client_socket,
                             {"cmd": "file", "response": "accept", "target": data["user"], "user": self.user,
                              "ip": user_address})
                        file_server(data)
                    else:
                        send(self.client_socket,
                             {"cmd": "file", "response": "reject", "target": data["user"], "user": self.user,
                              "ip": user_address})
            elif data["cmd"] == "game":
                if data["response"] == "accept":
                    game_client(data)
                elif data["response"] == "":
                    response = messagebox.askyesno("游戏邀请", f"{data['user']} 向您发出游戏邀请，是否接受？")
                    if response:
                        send(self.client_socket,
                             {"cmd": "game", "response": "accept", "target": data["user"], "user": self.user,
                              "ip": user_address})
                        game_server()
                    else:
                        send(self.client_socket,
                             {"cmd": "game", "response": "reject", "target": data["user"], "user": self.user,
                              "ip": user_address})
            elif data["cmd"] == 'money':
                num = data['num']
                warning = data['warning']
                if warning == 1:
                    messagebox.showinfo("余额不足", f"余额不足，您的余额为{num}。")
                else:
                    messagebox.showinfo("红包来了", f"{data['user']} 给您发了 {data['num']}元。")

    # 发送消息
    def send_message(self):
        global to_speaker, target
        message = self.entry_message.get()
        if message:
            if to_speaker == 0:
                send(self.client_socket, {"cmd": "broadcast", "msg": f"{message}\n", "user": self.user})
            else:
                if target != self.user:
                    send(self.client_socket,
                         {"cmd": "sendmsg", "msg": f"{message}\n", "user": self.user, "target": target})
                else:
                    self.chat_text.insert("end", "不能向自己发送消息\n")
        self.entry_message.delete(0, tk.END)

    # 请求视频通话
    def request_video(self):
        global target
        if target == None:
            messagebox.showinfo(f"请先选择对象（点击列表成员即可）")
        send(self.client_socket, {"cmd": "video_call", "user": self.user, "target": target, "response": ""})

    # 发送文件
    def send_file(self):
        global target, filename, user_address
        if target == None:
            messagebox.showinfo(f"请先选择对象（点击列表成员即可）")
        filename = tk.filedialog.askopenfilename()
        if filename:
            filename_short = os.path.basename(filename)
            send(self.client_socket,
                 {"cmd": "file", "user": self.user, "target": target, "response": "", "ip": user_address,
                  'filename': filename_short})

    def game(self):
        global target
        if target == None:
            messagebox.showinfo(f"请先选择对象（点击列表成员即可）")
        send(self.client_socket,
             {"cmd": "game", "user": self.user, "target": target, "response": "", "ip": user_address})

    def money(self):
        root_money = tk.Tk()
        money_gui = Money(root_money, self.client_socket, self.user)
        root_money.mainloop()

    # 启动聊天窗口
    def start(self):
        self.master.mainloop()

    # 关闭socket连接
    def close_socket(self):
        send(self.client_socket, {"cmd": "close", "user": self.user})

    # 销毁窗口
    def destroy(self):
        self.close_socket()
        self.master.destroy()


# 发送视频帧函数
def send_frame(client_socket, user, target):
    global close_video
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    while cap.isOpened() and not close_video:
        ret, frame = cap.read()
        if not ret:
            break
        _, buffer = cv2.imencode(".jpg", frame)
        jpg_as_text = base64.b16encode(buffer).decode('utf-8')
        send(client_socket, {"cmd": "frame", "frame": jpg_as_text, "user": user, "target": target})
        if cv2.waitKey(1) & 0xFF == ord('q'):
            close_video = 1
    cap.release()
    cv2.destroyAllWindows()


# 视频通话函数
def video(client_socket, user, target):
    global close_video
    close_video = 0
    thread = threading.Thread(target=send_frame, args=(client_socket, user, target))
    thread.start()


# 获取文件MD5值
def get_file_md5(file_path):
    md5obj = hashlib.md5()
    maxbuf = 8192
    with open(file_path, 'rb') as f:
        while buf := f.read(maxbuf):
            md5obj.update(buf)
    return md5obj.hexdigest().upper()


# 文件服务器
def file_server(data):
    global user_address
    addr = (user_address, 1031)
    server = socket(AF_INET, SOCK_STREAM)
    server.bind(addr)
    server.listen(5)
    client_socket, addr = server.accept()
    with open(data['filename'], "wb") as f:
        while fdata := client_socket.recv(1024):
            f.write(fdata)
    client_socket.close()
    server.close()
    messagebox.showinfo('注意', '文件已接受！')


# 文件客户端
def file_client(data):
    global filename
    addr = (data['ip'], 1031)
    client = socket(AF_INET, SOCK_STREAM)
    client.connect(addr)
    with open(filename, 'rb') as f:
        while fdata := f.read(1024):
            client.send(fdata)
    client.close()
    messagebox.showinfo('注意', '文件发送成功！')


def set_chess_board():
    x, y = 0, 0
    while True:
        if x == 400:
            x = 0
            y += 40
            if y < 400:
                chess_board.append([])
        if y == 400:
            break
        chess_board[-1].append([x, y])
        x += 40


def draw_board():
    for i in chess_board:
        for j in i:
            screen.blit(img_board, (j[0], j[1]))
            pygame.display.update()


def server_set_chess(event):
    if event.type == MOUSEBUTTONDOWN:
        pos = pygame.mouse.get_pos()
        for i in range(len(chess_board)):
            for j in range(len(chess_board[i])):
                if chess_board[i][j][0] < pos[0] < chess_board[i][j][0] + 40 and chess_board[i][j][1] < pos[1] < \
                        chess_board[i][j][1] + 40:
                    if chess_exist[i][j] == 0:
                        black_chess.append([i, j])
                        bcx.append(black_chess[-1][0])
                        bcy.append(black_chess[-1][1])
                        msg.extend((i, j))
                        chess_exist[i][j] = 1
                        pygame.display.update()
                        return 1


# 默认棋子类型为0
def client_set_chess(event):
    if event.type == MOUSEBUTTONDOWN:
        pos = pygame.mouse.get_pos()
        for i in range(len(chess_board)):
            for j in range(len(chess_board[i])):
                if chess_board[i][j][0] < pos[0] < chess_board[i][j][0] + 40 and chess_board[i][j][1] < pos[1] < \
                        chess_board[i][j][1] + 40:
                    if chess_exist[i][j] == 0:
                        white_chess.append([i, j])
                        wcx.append(white_chess[-1][0])
                        wcy.append(white_chess[-1][1])
                        msg.extend((i, j))
                        chess_exist[i][j] = 1
                        pygame.display.update()
                        return 1


def draw_chess():
    for i in white_chess:
        screen.blit(img_wchess, (i[1] * 40, i[0] * 40))
    for i in black_chess:
        screen.blit(img_bchess, (i[1] * 40, i[0] * 40))
    pygame.display.update()


def row_column_win(x, m, n, chess):
    for i in x:
        if x[i] >= 5:
            xy = []
            for j in chess:
                if j[m] == i:
                    xy.append(j[n])
            xy.sort()
            count = 0
            for j in range(len(xy) - 1):
                if xy[j] + 1 == xy[j + 1]:
                    count += 1
                else:
                    count = 0
            if count >= 4:
                return 1


def xiejiao_win(chess):
    x, y = [], []
    chess.sort()
    for i in chess:
        x.append(i[0])
        y.append(i[1])
    c, first, last = 0, 0, 0
    for i in range(len(x) - 1):
        if x[i + 1] != x[i]:
            if x[i] + 1 == x[i + 1]:
                c += 1
                last = i + 1
            else:
                if c < 4:
                    first = i + 1
                    c = 0
                else:
                    last = i
                    print(last)
                    break
        else:
            last = i + 1
    if c >= 4:
        dis = []
        for i in range(first, last + 1):
            dis.append(x[i] - y[i])
        count = Counter(dis)
        for i in count:
            if count[i] >= 5:
                return 1
        dis = []
        x2 = [i * (-1) for i in x]
        for i in range(first, last + 1):
            dis.append(x2[i] - y[i])
        count = Counter(dis)
        for i in count:
            if count[i] >= 5:
                return 1


def gameover():
    wcx_count, wcy_count, bcx_count, bcy_count = Counter(wcx), Counter(wcy), Counter(bcx), Counter(bcy)
    if row_column_win(wcx_count, 0, 1, white_chess) == 1:
        return 1
    elif row_column_win(bcx_count, 0, 1, black_chess) == 1:
        return 0
    elif row_column_win(wcy_count, 1, 0, white_chess) == 1:
        return 1
    elif row_column_win(bcy_count, 1, 0, black_chess) == 1:
        return 0
    elif xiejiao_win(white_chess) == 1:
        return 1
    elif xiejiao_win(black_chess) == 1:
        return 0


def draw_text(text, x, y, size):
    pygame.font.init()
    fontObj = pygame.font.SysFont('SimHei', size)
    textSurfaceObj = fontObj.render(text, True, white, black)
    textRectObj = textSurfaceObj.get_rect()
    textRectObj.center = (x, y)
    screen.blit(textSurfaceObj, textRectObj)
    pygame.display.update()


# 游戏服务端
def game_server():
    global user_address, screen, msg, black_chess, white_chess, wcx, wcy, bcx, bcy
    addr = (user_address, 1032)
    server = socket(AF_INET, SOCK_STREAM)
    server.bind(addr)
    server.listen(1)
    client_socket, addr = server.accept()
    screen = pygame.display.set_mode((400, 450))
    inputs = [server, client_socket]
    pygame.display.set_caption('五子棋')
    pygame.init()
    set_chess_board()
    draw_board()
    settable = 1
    msg = []
    black_chess, white_chess = [], []
    wcx, wcy, bcx, bcy = [], [], [], []
    while True:
        rs, ws, es = select.select(inputs, [], [], 0)
        flag_exit = 0
        for r in rs:
            data, addr = r.recvfrom(BUFSIZE)
            disconnected = not data
            draw_text('你的回合', 200, 420, 15)
            if disconnected:
                inputs.remove(r)
                draw_text('对手掉线', 200, 420, 15)
                while True:
                    for event in pygame.event.get():
                        if event.type == QUIT:
                            pygame.quit()
                            sys.exit()
            else:
                data = json.loads(data)
                settable = 1
                white_chess.append(data)
                wcx.append(data[0])
                wcy.append(data[1])
        for event in pygame.event.get():
            if event.type == QUIT:
                pygame.quit()
                server.close()
                flag_exit = 1
                break
            if settable == 1:
                if server_set_chess(event) == 1:
                    draw_text('对手回合', 200, 420, 15)
                    settable = 0
                    msg1 = json.dumps(msg)
                    client_socket.send(msg1.encode())
                    msg = []
        if flag_exit == 1:
            break
        draw_chess()
        if gameover() == 1:
            draw_text('你输了！', 200, 420, 15)
            while True:
                flag_event = 0
                for event in pygame.event.get():
                    if event.type == QUIT:
                        pygame.quit()
                        flag_event = 1
                        break
                if flag_event == 1:
                    break
            break
        elif gameover() == 0:
            draw_text('你赢了！', 200, 420, 15)
            while True:
                flag_event = 0
                for event in pygame.event.get():
                    if event.type == QUIT:
                        pygame.quit()
                        flag_event = 1
                        break
                if flag_event == 1:
                    break
            break
    client_socket.close()
    server.close()


# 游戏客户端
def game_client(data):
    global screen, msg, black_chess, white_chess, wcx, wcy, bcx, bcy
    addr = (data['ip'], 1032)
    client = socket(AF_INET, SOCK_STREAM)
    client.connect(addr)
    screen = pygame.display.set_mode((400, 450))
    inputs = [client]
    pygame.display.set_caption('五子棋')
    pygame.init()
    set_chess_board()
    draw_board()
    settable = 0
    msg = []
    black_chess, white_chess = [], []
    wcx, wcy, bcx, bcy = [], [], [], []
    while True:
        rs, ws, es = select.select(inputs, [], [], 0)
        flag_exit = 0
        for r in rs:
            if r is client:
                data, addr = r.recvfrom(BUFSIZE)
                draw_text('你的回合', 200, 420, 15)
                data = json.loads(data)
                settable = 1
                black_chess.append(data)
                bcx.append(data[0])
                bcy.append(data[1])
        for event in pygame.event.get():
            if event.type == QUIT:
                client.close()
                pygame.quit()
                flag_exit = 1
                break
            if settable == 1:
                if client_set_chess(event) == 1:
                    draw_text('对手回合', 200, 420, 15)
                    settable = 0
                    msg1 = json.dumps(msg)
                    client.send(msg1.encode())
                    msg = []
        if flag_exit == 1:
            break
        draw_chess()
        if gameover() == 1:
            draw_text('你赢了！', 200, 420, 15)
            while True:
                flag_event = 0
                for event in pygame.event.get():
                    if event.type == QUIT:
                        pygame.quit()
                        flag_event = 1
                        break
                if flag_event == 1:
                    break
            break
        elif gameover() == 0:
            draw_text('你输了！', 200, 420, 15)
            while True:
                flag_event = 0
                for event in pygame.event.get():
                    if event.type == QUIT:
                        pygame.quit()
                        flag_event = 1
                        break
                if flag_event == 1:
                    break
            break
    client.close()


# 用户选择处理
def user_list_select(event=None):
    global to_speaker, chat_gui, target
    selection_index = chat_gui.user_list.curselection()
    if selection_index:
        to_speaker = selection_index[0]
        target = list(chat_gui.users.keys())[to_speaker]
        send(chat_gui.client_socket, {"cmd": "history", "target": target, "user": chat_gui.user})


# 主函数
if __name__ == "__main__":
    root = tk.Tk()
    login_gui = UserLogin(root)
    root.mainloop()
    input("please input any key to exit!")
