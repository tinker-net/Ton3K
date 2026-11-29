#pragma once
// Windows anonymous pipe adapter. Python passes inherited Win32 HANDLE values;
// the engine converts each into a binary CRT descriptor with clear ownership.
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#include <cstdint>
#include <cerrno>
#include <chrono>
#include <thread>
#include <stdexcept>
#include <string>
using ssize_t = intptr_t;
constexpr int STDIN_FILENO=0;
#ifndef ESTRPIPE
#define ESTRPIPE 86
#endif
#ifndef EWOULDBLOCK
#define EWOULDBLOCK EAGAIN
#endif
inline int import_pipe(const std::string& v,bool writable) {
    auto handle=static_cast<intptr_t>(std::stoull(v));
    int fd=_open_osfhandle(handle,_O_BINARY|(writable?_O_WRONLY:_O_RDONLY));
    if(fd<0)throw std::runtime_error("Cannot import Windows pipe");
    return fd;
}
inline int pipe(int* f){return _pipe(f,65536,_O_BINARY);}
inline int close(int fd){return _close(fd);}
inline ssize_t read(int fd,void* data,size_t n){
    DWORD available=0;
    auto h=reinterpret_cast<HANDLE>(_get_osfhandle(fd));
    if(!PeekNamedPipe(h,nullptr,0,nullptr,&available,nullptr)){
        if(GetLastError()==ERROR_BROKEN_PIPE)return 0;
        errno=EIO;return -1;
    }
    if(!available){errno=EAGAIN;return -1;}
    return _read(fd,data,static_cast<unsigned>(n<available?n:available));
}
inline ssize_t write(int fd,const void* data,size_t n){
    return _write(fd,data,static_cast<unsigned>(n));
}
struct pollfd{int fd;short events,revents;};
constexpr short POLLIN=1;
inline int poll(pollfd* p,unsigned n,int timeout){
    if(n!=1)return -1;
    auto deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(timeout);
    do {
        DWORD available=0;
        auto h=reinterpret_cast<HANDLE>(_get_osfhandle(p->fd));
        if(!PeekNamedPipe(h,nullptr,0,nullptr,&available,nullptr)){p->revents=0;return 1;}
        if(available){p->revents=POLLIN;return 1;}
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }while(std::chrono::steady_clock::now()<deadline);
    return 0;
}
inline void nonblocking(int fd,const char*){_setmode(fd,_O_BINARY);}
inline void ignore_sigpipe(){}
#else
#include <unistd.h>
#include <poll.h>
#include <fcntl.h>
#include <csignal>
#include <stdexcept>
#include <string>
inline int import_pipe(const std::string& v,bool){return std::stoi(v);}
inline void nonblocking(int fd,const char* what){int flags=fcntl(fd,F_GETFL);if(flags<0||fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0)throw std::runtime_error(what);}
inline void ignore_sigpipe(){std::signal(SIGPIPE,SIG_IGN);}
#endif
