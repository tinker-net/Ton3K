#include "metronome.h"

#include <lv2/atom/forge.h>
#include <lv2/atom/util.h>
#include <lv2/core/lv2.h>
#include <lv2/patch/patch.h>
#include <lv2/state/state.h>
#include <lv2/urid/urid.h>
#include <lv2/worker/worker.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

extern char** environ;

namespace {
constexpr char metroUri[] = "https://github.com/tinker-net/Ton3K/lv2/metronome";
constexpr char practiceUri[] = "https://github.com/tinker-net/Ton3K/lv2/practice";
constexpr char trackUri[] = "https://github.com/tinker-net/Ton3K/lv2/practice#track";
constexpr size_t pathSize = 4096;

enum AudioPorts { inLeft, inRight, outLeft, outRight };
float value(float* port, float fallback, float low, float high) {
    return port && std::isfinite(*port) ? std::clamp(*port, low, high) : fallback;
}
float sample(float* port, unsigned i) { return port ? port[i] : 0.f; }

struct Metro {
    enum Ports { enabled=4, bpm, beats, volume, accent, pulseLamp, accentLamp, beatNumber, count };
    std::array<float*, count> ports{};
    PracticeMetronome clock;
    const unsigned lampLength;
    unsigned lamp=0, beat=0;
    explicit Metro(double rate): clock(rate), lampLength(static_cast<unsigned>(rate*.14)) {}
    void run(unsigned n) {
        const bool on=value(ports[enabled],0,0,1)>.5f;
        clock.set(on, std::lround(value(ports[bpm],120,30,300)),
                  std::lround(value(ports[beats],4,1,12)), value(ports[volume],.15f,0,.5f));
        const float emphasis=value(ports[accent],1,0,1);
        if (!on) { lamp=0; beat=0; }
        for(unsigned i=0;i<n;++i){
            float click=0;
            if(unsigned tick=clock.mix(&click,1,true,emphasis)){beat=tick;lamp=lampLength;}
            if(ports[outLeft])ports[outLeft][i]=sample(ports[inLeft],i)+click;
            if(ports[outRight])ports[outRight][i]=sample(ports[inRight],i)+click;
            if(lamp)--lamp;
        }
        if(ports[pulseLamp])*ports[pulseLamp]=lamp!=0;
        if(ports[accentLamp])*ports[accentLamp]=lamp!=0&&beat==1&&emphasis>0;
        if(ports[beatNumber])*ports[beatNumber]=static_cast<float>(beat);
    }
};

struct Track {
    std::vector<float> audio;
    size_t frames() const { return audio.size()/2; }
};
struct Job {
    Track* retire=nullptr;
    char path[pathSize]{};
    float speed=1, pitch=0;
};
struct Result { Track* track=nullptr; };
using namespace std::chrono_literals;

// Executed only by the LV2 Worker. ffmpeg performs decoding, resampling and pitch/time
// processing. Its output and runtime are bounded to keep library operations predictable.
std::unique_ptr<Track> decode(const Job& job,unsigned rate) {
    auto track=std::make_unique<Track>();
    auto freq=std::to_string(rate);
    double ratio=std::pow(2.,job.pitch/12.);
    auto filter=job.pitch==0 ? "atempo="+std::to_string(job.speed) :
        "rubberband=tempo="+std::to_string(job.speed)+":pitch="+std::to_string(ratio);
    std::vector<const char*> args={"ffmpeg","-nostdin","-v","error","-threads","1","-filter_threads","1",
        "-protocol_whitelist","file,pipe","-i",job.path,"-vn"};
    if(job.speed!=1||job.pitch!=0)args.insert(args.end(),{"-af",filter.c_str()});
    args.insert(args.end(),{"-ac","2","-ar",freq.c_str(),"-f","f32le","pipe:1",nullptr});
    int pipefd[2];
    if(pipe2(pipefd,O_CLOEXEC)<0)return {};
    posix_spawn_file_actions_t actions;
    if(posix_spawn_file_actions_init(&actions)){
        close(pipefd[0]);close(pipefd[1]);return {};
    }
    int error=posix_spawn_file_actions_adddup2(&actions,pipefd[1],STDOUT_FILENO);
    if(!error)error=posix_spawn_file_actions_addopen(&actions,STDERR_FILENO,"/dev/null",O_WRONLY,0);
    pid_t child{};
    if(!error)error=posix_spawnp(&child,"ffmpeg",&actions,nullptr,
            const_cast<char* const*>(args.data()),environ);
    posix_spawn_file_actions_destroy(&actions);
    close(pipefd[1]);
    if(error){close(pipefd[0]);return {};}
    auto deadline=std::chrono::steady_clock::now()+45s;
    const size_t limit=static_cast<size_t>(rate)*2*600;
    std::array<float,8192> block{};
    size_t partial=0;
    bool complete=false;
    try {
        while(std::chrono::steady_clock::now()<deadline){
            pollfd wait{pipefd[0],POLLIN,0};
            int ready=poll(&wait,1,250);
            if(ready<0){if(errno==EINTR)continue;break;}
            if(!ready)continue;
            auto* bytes=reinterpret_cast<char*>(block.data());
            auto size=read(pipefd[0],bytes+partial,sizeof(block)-partial);
            if(size<0){if(errno==EINTR)continue;break;}
            if(size==0){complete=partial==0;break;}
            size_t total=static_cast<size_t>(size)+partial;
            size_t samples=total/sizeof(float);
            if(track->audio.size()+samples>limit)break;
            track->audio.insert(track->audio.end(),block.begin(),block.begin()+samples);
            partial=total%sizeof(float);
            std::memmove(bytes,bytes+samples*sizeof(float),partial);
        }
    } catch(...) { complete=false; }
    close(pipefd[0]);
    int status=0;
    pid_t waited=0;
    if(complete){
        while((waited=waitpid(child,&status,WNOHANG))==0&&std::chrono::steady_clock::now()<deadline){
            poll(nullptr,0,10);
        }
    }
    if(waited!=child){
        kill(child,SIGKILL);
        while(waitpid(child,&status,0)<0&&errno==EINTR){}
        return {};
    }
    if(!WIFEXITED(status)||WEXITSTATUS(status)||!track->frames())return {};
    return track;
}

struct Practice {
    enum Ports { controlIn=4, notifyOut, playing, level, speed, pitch, looping, loopA, loopB,
                 seek, go, restart, position, ready, loading, failed, count };
    std::array<void*,count> ports{};
    LV2_URID_Map& map;
    LV2_Worker_Schedule& worker;
    unsigned rate;
    LV2_URID pathType, uridType, objectType, patchSet, patchGet, property, patchValue, trackId;
    LV2_Atom_Forge forge{};
    Track* track=nullptr;
    Track* retired=nullptr;
    Job wanted{}, requested{};
    std::array<std::atomic<char>,pathSize> savedPath{};
    std::atomic<unsigned> pathVersion{0};
    size_t frame=0;
    unsigned settle=0;
    bool dirty=false, busy=false, shouldNotify=true, error=false, startAgain=false;
    bool lastPlaying=false, lastGo=false, lastRestart=false;

    Practice(double rate,LV2_URID_Map& map,LV2_Worker_Schedule& worker)
      : map(map),worker(worker),rate(static_cast<unsigned>(rate)),pathType(urid(LV2_ATOM__Path)),
        uridType(urid(LV2_ATOM__URID)),objectType(urid(LV2_ATOM__Object)),
        patchSet(urid(LV2_PATCH__Set)),patchGet(urid(LV2_PATCH__Get)),property(urid(LV2_PATCH__property)),
        patchValue(urid(LV2_PATCH__value)),trackId(urid(trackUri)) {
        for(auto& byte:savedPath)std::atomic_init(&byte,char{});
        lv2_atom_forge_init(&forge,&map);
    }
    ~Practice(){delete track;delete retired;}
    LV2_URID urid(const char* uri){return map.map(map.handle,uri);}
    float* port(unsigned index) const {return static_cast<float*>(ports[index]);}
    void setPath(const char* path,unsigned bytes){
        if(bytes==0||bytes>pathSize||path[bytes-1]!='\0'||std::memchr(path,'\0',bytes-1))return;
        if(std::strcmp(path,wanted.path)==0)return;
        std::memcpy(wanted.path,path,bytes);
        // State save may be called while the audio thread receives a new path.
        pathVersion.fetch_add(1);
        for(unsigned i=0;i<bytes;i++)savedPath[i].store(path[i]);
        pathVersion.fetch_add(1);
        dirty=shouldNotify=startAgain=true;
        settle=0;
        error=false;
    }
    void messages(){
        auto* seq=static_cast<const LV2_Atom_Sequence*>(ports[controlIn]);
        if(!seq||seq->atom.type!=forge.Sequence)return;
        LV2_ATOM_SEQUENCE_FOREACH(seq,event){
            if(event->body.type!=objectType||event->body.size<sizeof(LV2_Atom_Object_Body))continue;
            auto* obj=reinterpret_cast<const LV2_Atom_Object*>(&event->body);
            const LV2_Atom* field=nullptr;
            const LV2_Atom* data=nullptr;
            lv2_atom_object_get(obj,property,&field,patchValue,&data,0);
            bool relevant=field&&field->type==uridType&&field->size==sizeof(LV2_URID)&&
                reinterpret_cast<const LV2_Atom_URID*>(field)->body==trackId;
            if(obj->body.otype==patchGet&&(!field||relevant))shouldNotify=true;
            if(obj->body.otype==patchSet&&relevant&&data&&data->type==pathType)
                setPath(static_cast<const char*>(LV2_ATOM_BODY_CONST(data)),data->size);
        }
    }
    void notify(){
        auto* seq=static_cast<LV2_Atom_Sequence*>(ports[notifyOut]);
        if(!seq)return;
        const auto capacity=seq->atom.size;
        lv2_atom_forge_set_buffer(&forge,reinterpret_cast<uint8_t*>(seq),capacity);
        LV2_Atom_Forge_Frame sequence,object;
        if(!lv2_atom_forge_sequence_head(&forge,&sequence,0))return;
        const auto length=std::strlen(wanted.path);
        if(shouldNotify&&capacity>=length+128){
            lv2_atom_forge_frame_time(&forge,0);
            lv2_atom_forge_object(&forge,&object,0,patchSet);
            lv2_atom_forge_key(&forge,property);lv2_atom_forge_urid(&forge,trackId);
            lv2_atom_forge_key(&forge,patchValue);lv2_atom_forge_path(&forge,wanted.path,length);
            lv2_atom_forge_pop(&forge,&object);
            shouldNotify=false;
        }
        lv2_atom_forge_pop(&forge,&sequence);
    }
    void queue(unsigned n){
        if(retired){
            Job garbage{};
            garbage.retire=retired;
            if(worker.schedule_work(worker.handle,sizeof(garbage),&garbage)==LV2_WORKER_SUCCESS)retired=nullptr;
        }
        auto tempo=value(port(speed),1,.5f,1.5f);
        auto shift=value(port(pitch),0,-12,12);
        if(tempo!=wanted.speed||shift!=wanted.pitch){
            wanted.speed=tempo;wanted.pitch=shift;
            if(wanted.path[0]){dirty=true;settle=rate/4;}
        }
        if(settle){settle=n>=settle?0:settle-n;return;}
        if(!dirty||busy||retired)return;
        if(!wanted.path[0]){
            retired=track;track=nullptr;frame=0;dirty=false;startAgain=false;return;
        }
        requested=wanted;busy=true;dirty=false;
        if(worker.schedule_work(worker.handle,sizeof(requested),&requested)!=LV2_WORKER_SUCCESS){
            busy=false;dirty=true;
        }
    }
    void loaded(Track* data){
        busy=false;
        if(dirty||std::strcmp(wanted.path,requested.path)!=0){retired=data;return;}
        const double previous=track&&track->frames()?double(frame)/track->frames():0.;
        retired=track;track=data;
        frame=startAgain||!track?0:static_cast<size_t>(previous*track->frames());
        startAgain=false;error=track==nullptr;
    }
    void run(unsigned n){
        messages();queue(n);notify();
        const bool on=value(port(playing),0,0,1)>.5f;
        const bool goNow=value(port(go),0,0,1)>.5f;
        const bool restartNow=value(port(restart),0,0,1)>.5f;
        const float gain=value(port(level),.35f,0,1);
        const size_t frames=track&&!startAgain?track->frames():0;
        size_t first=static_cast<size_t>(frames*value(port(loopA),0,0,100)/100.);
        size_t last=static_cast<size_t>(frames*value(port(loopB),100,0,100)/100.);
        bool loop=value(port(looping),0,0,1)>.5f&&first<last;
        if(goNow&&!lastGo)frame=static_cast<size_t>(frames*value(port(seek),0,0,100)/100.);
        if((restartNow&&!lastRestart)||(on&&!lastPlaying&&frame>=frames))frame=loop?first:0;
        if(on&&!lastPlaying&&loop&&frame<first)frame=first;
        for(unsigned i=0;i<n;++i){
            float left=0,right=0;
            if(on&&frames){
                if(loop&&frame>=last)frame=first;
                if(frame<frames){left=track->audio[frame*2]*gain;right=track->audio[frame*2+1]*gain;++frame;}
            }
            if(port(outLeft))port(outLeft)[i]=sample(port(inLeft),i)+left;
            if(port(outRight))port(outRight)[i]=sample(port(inRight),i)+right;
        }
        if(port(position))*port(position)=frames?100.f*frame/frames:0.f;
        if(port(ready))*port(ready)=frames!=0;
        if(port(loading))*port(loading)=busy||dirty;
        if(port(failed))*port(failed)=error;
        lastPlaying=on;lastGo=goNow;lastRestart=restartNow;
    }
};

template<class T> LV2_Handle instantiate(const LV2_Descriptor*,double rate,const char*,const LV2_Feature* const* features){
    try {
        if(!std::isfinite(rate)||rate<8000||rate>192000)return nullptr;
        if constexpr(std::is_same_v<T,Metro>)return new Metro(rate);
        else {
            LV2_URID_Map* map=nullptr;
            LV2_Worker_Schedule* worker=nullptr;
            for(;features&&*features;++features){
                const auto& f=**features;
                if(!std::strcmp(f.URI,LV2_URID__map))map=static_cast<LV2_URID_Map*>(f.data);
                if(!std::strcmp(f.URI,LV2_WORKER__schedule))worker=static_cast<LV2_Worker_Schedule*>(f.data);
            }
            return map&&worker?new Practice(rate,*map,*worker):nullptr;
        }
    }catch(...){return nullptr;}
}
template<class T> void connect(LV2_Handle instance,uint32_t index,void* data){
    auto& p=*static_cast<T*>(instance);
    if(index<p.ports.size()){
        using Port=typename decltype(p.ports)::value_type;
        p.ports[index]=static_cast<Port>(data);
    }
}
template<class T> void run(LV2_Handle instance,uint32_t count){static_cast<T*>(instance)->run(count);}
template<class T> void cleanup(LV2_Handle instance){delete static_cast<T*>(instance);}

LV2_Worker_Status work(LV2_Handle handle,LV2_Worker_Respond_Function respond,LV2_Worker_Respond_Handle dest,
                       uint32_t size,const void* data){
    if(size!=sizeof(Job))return LV2_WORKER_ERR_UNKNOWN;
    Job job;std::memcpy(&job,data,sizeof(job));
    if(job.retire){delete job.retire;return LV2_WORKER_SUCCESS;}
    std::unique_ptr<Track> track;
    try{track=decode(job,static_cast<Practice*>(handle)->rate);}catch(...){}
    Result result{track.get()};
    auto status=respond(dest,sizeof(result),&result);
    if(status==LV2_WORKER_SUCCESS)track.release();
    return status;
}
LV2_Worker_Status response(LV2_Handle handle,uint32_t size,const void* data){
    if(size!=sizeof(Result))return LV2_WORKER_ERR_UNKNOWN;
    Result result;std::memcpy(&result,data,sizeof(result));
    static_cast<Practice*>(handle)->loaded(result.track);
    return LV2_WORKER_SUCCESS;
}
template<class T> T* feature(const LV2_Feature* const* features,const char* uri){
    for(;features&&*features;++features)if(!std::strcmp((*features)->URI,uri))return static_cast<T*>((*features)->data);
    return nullptr;
}
void freePath(const LV2_Feature* const* features,char* path){
    if(auto* release=feature<LV2_State_Free_Path>(features,LV2_STATE__freePath))release->free_path(release->handle,path);
    else std::free(path);
}
LV2_State_Status save(LV2_Handle handle,LV2_State_Store_Function store,LV2_State_Handle state,uint32_t,
                      const LV2_Feature* const* features){
    auto& p=*static_cast<Practice*>(handle);
    std::array<char,pathSize> snapshot{};
    unsigned version;
    do {
        version=p.pathVersion.load();
        if(version&1)continue;
        for(size_t i=0;i<snapshot.size();i++){
            snapshot[i]=p.savedPath[i].load();
            if(snapshot[i]=='\0')break;
        }
    } while((version&1)||p.pathVersion.load()!=version);
    const char* path=snapshot.data();
    if(!*path)return LV2_STATE_SUCCESS;
    auto* map=feature<LV2_State_Map_Path>(features,LV2_STATE__mapPath);
    char* mapped=map?map->abstract_path(map->handle,path):nullptr;
    if(map&&!mapped)return LV2_STATE_ERR_UNKNOWN;
    if(mapped)path=mapped;
    auto status=store(state,p.trackId,path,std::strlen(path)+1,p.pathType,
                      LV2_STATE_IS_POD|(mapped?LV2_STATE_IS_PORTABLE:0));
    if(mapped)freePath(features,mapped);
    return status;
}
LV2_State_Status restore(LV2_Handle handle,LV2_State_Retrieve_Function retrieve,LV2_State_Handle state,uint32_t,
                         const LV2_Feature* const* features){
    auto& p=*static_cast<Practice*>(handle);
    size_t size=0;uint32_t type=0,flags=0;
    auto* path=static_cast<const char*>(retrieve(state,p.trackId,&size,&type,&flags));
    if(!path){p.setPath("",1);return LV2_STATE_SUCCESS;}
    if(type!=p.pathType||size==0||size>pathSize||path[size-1]!='\0')return LV2_STATE_ERR_BAD_TYPE;
    auto* map=feature<LV2_State_Map_Path>(features,LV2_STATE__mapPath);
    char* absolute=map&&flags&LV2_STATE_IS_PORTABLE?map->absolute_path(map->handle,path):nullptr;
    if(map&&(flags&LV2_STATE_IS_PORTABLE)&&!absolute)return LV2_STATE_ERR_UNKNOWN;
    if(absolute){p.setPath(absolute,std::strlen(absolute)+1);freePath(features,absolute);}
    else p.setPath(path,size);
    return LV2_STATE_SUCCESS;
}
const void* extension(const char* uri){
    static const LV2_Worker_Interface worker{work,response,nullptr};
    static const LV2_State_Interface state{save,restore};
    if(!std::strcmp(uri,LV2_WORKER__interface))return &worker;
    if(!std::strcmp(uri,LV2_STATE__interface))return &state;
    return nullptr;
}
const void* none(const char*){return nullptr;}
const LV2_Descriptor metro{metroUri,instantiate<Metro>,connect<Metro>,nullptr,run<Metro>,nullptr,cleanup<Metro>,none};
const LV2_Descriptor practice{practiceUri,instantiate<Practice>,connect<Practice>,nullptr,run<Practice>,nullptr,cleanup<Practice>,extension};
}

LV2_SYMBOL_EXPORT const LV2_Descriptor* lv2_descriptor(uint32_t index){
    if(index==0)return &metro;
    if(index==1)return &practice;
    return nullptr;
}
