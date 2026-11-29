#include "plugins.cpp"
#include <cassert>
#include <iostream>
#include <map>

struct TestHost {
    std::map<std::string,LV2_URID> ids;
    LV2_URID_Map map{this,[](void* self,const char* uri){
        auto& ids=static_cast<TestHost*>(self)->ids;
        return ids.emplace(uri,ids.size()+1).first->second;
    }};
    LV2_Worker_Schedule worker{this,[](void* self,uint32_t bytes,const void* data){
        auto& host=*static_cast<TestHost*>(self);
        return work(host.instance,[](void* dest,uint32_t n,const void* reply){
            return response(dest,n,reply);
        },host.instance,bytes,data);
    }};
    LV2_Handle instance=nullptr;
};

int main(int argc,char** argv){
    assert(argc==2);
    Metro metronome(44100);
    float click[512]{}, enabled=1,bpm=120,pulse=0,accent=0,beat=0;
    metronome.ports[outLeft]=click;
    metronome.ports[Metro::enabled]=&enabled;
    metronome.ports[Metro::bpm]=&bpm;
    metronome.ports[Metro::pulseLamp]=&pulse;
    metronome.ports[Metro::accentLamp]=&accent;
    metronome.ports[Metro::beatNumber]=&beat;
    metronome.run(512);
    assert(pulse==1&&accent==1&&beat==1);
    assert(*std::max_element(click,click+512)>.01);
    for(unsigned n=512;n<22050;n+=512)metronome.run(std::min(512u,22050-n));
    metronome.run(1);
    assert(beat==2&&pulse==1&&accent==0);
    enabled=0;
    metronome.run(1);
    assert(beat==0&&pulse==0&&click[0]==0);

    TestHost host;
    Practice practice(48000,host.map,host.worker);
    host.instance=&practice;
    float on=1,gain=.5f,left[256]{},right[256]{},status=0;
    practice.ports[Practice::playing]=&on;
    practice.ports[Practice::level]=&gain;
    practice.ports[Practice::ready]=&status;
    practice.ports[outLeft]=left;
    practice.ports[outRight]=right;
    alignas(8) std::array<uint8_t,8192> buffer{};
    LV2_Atom_Forge forge;
    LV2_Atom_Forge_Frame seq,obj;
    lv2_atom_forge_init(&forge,&host.map);
    lv2_atom_forge_set_buffer(&forge,buffer.data(),buffer.size());
    lv2_atom_forge_sequence_head(&forge,&seq,0);
    lv2_atom_forge_frame_time(&forge,0);
    lv2_atom_forge_object(&forge,&obj,0,practice.patchSet);
    lv2_atom_forge_key(&forge,practice.property);lv2_atom_forge_urid(&forge,practice.trackId);
    lv2_atom_forge_key(&forge,practice.patchValue);lv2_atom_forge_path(&forge,argv[1],std::strlen(argv[1]));
    lv2_atom_forge_pop(&forge,&obj);lv2_atom_forge_pop(&forge,&seq);
    practice.ports[Practice::controlIn]=buffer.data();
    practice.run(256);
    assert(status==1&&practice.track&&practice.frame==256);
    assert(*std::max_element(left,left+256)>.01);
    practice.ports[Practice::controlIn]=nullptr;
    on=0;
    practice.run(256);
    assert(practice.frame==256&&left[100]==0);
    float percentA=50, percentB=51, looping=1, restartAtA=1;
    practice.ports[Practice::loopA]=&percentA;
    practice.ports[Practice::loopB]=&percentB;
    practice.ports[Practice::looping]=&looping;
    practice.ports[Practice::restart]=&restartAtA;
    on=1;
    practice.run(256);
    assert(practice.frame>=practice.track->frames()*.5&&practice.frame<=practice.track->frames()*.51);
    std::cout<<"Metronome pulses, LV2 patch loading, stereo playback, pause and A/B loop passed\n";
}
