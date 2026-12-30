#version 300 es
precision highp float;precision highp int;
uniform vec4 uV,uA;uniform vec2 uH;uniform vec3 uC,uL,uR,uS,uRoom,uP,uBg,uN,uB0,uB1;uniform vec4 uD;uniform float uQ,uM,uJ,uG;uniform vec3 uK;uniform vec2 uW;uniform float uZ,uT;uniform int uI;uniform vec4 uO[12],uX[12];uniform float uE[32],uF[32];out vec4 o;
float bx(vec3 p,vec3 b,float r){vec3 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;}
float cy(vec3 p,float r,float h,float e){vec2 d=abs(vec2(length(p.xy),p.z))-vec2(r,h)+e;return min(max(d.x,d.y),0.)+length(max(d,0.))-e;}
float sm(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
vec2 U(vec2 a,vec2 b){return a.x<b.x?a:b;}
vec2 fw(vec3 s){return normalize(uS.xy-s.xy+vec2(1e-4));}
vec3 loc(vec3 p,vec3 s){vec2 f=fw(s);vec3 q=p-s;return vec3(dot(q.xy,vec2(f.y,-f.x)),dot(q.xy,f),q.z);}
bool onDesk(vec3 s){return abs(s.x-uD.x)<uD.w&&s.y>uD.y&&s.y-.1<uD.z&&s.z>uZ+.05;}
// KH 80, drawn from the real one: 154 x 233 x 194 mm. x to the right, y out of the front, z up; the front's middle is 0.
const vec2 WO=vec2(0,-.041),TW=vec2(0,.0645),LG=vec2(-.0615,.0245);
float sx(float a,float b,float k){return -sm(-a,-b,k);}
vec2 spk(vec3 p,vec3 s){float b=length(p-s)-.3;if(b>.25)return vec2(b,1.);vec3 q=loc(p,s);b=bx(q-vec3(0,-.095,0),vec3(.077,.099,.1165),.011);if(b>.03)return vec2(b,1.);float rw=length(q.xz-WO),rt=length(q.xz-TW),a=abs(q.x);
 float d=max(bx(q-vec3(0,-.097,0),vec3(.077,.097,.1165),.011),-.026-q.y);d=min(d,bx(q-vec3(0,-.109,0),vec3(.0762,.085,.1157),.005));
 d=sm(d,length(vec2(rw-.0574,q.y+.0022))-.0050,.010);
 d=sx(d,-(length((q-vec3(0,.007,TW.y+.001))/vec3(.0655,.026,.0435))-1.)*.026,.011);
 float h=max(max(a-.0685,-.1-q.z),max((q.z+.058+(.0685-a)*.95)*.72,.0640-rw));d=sx(d,-max(h,-.07-q.y),.006);
 d=max(d,-max(rw-.0528,-.011-q.y));d=max(d,-max(rt-.0176,-.027-q.y));vec2 r=vec2(d,1.);
 r=U(r,vec2(max(max(length(vec3(q.x,q.y+.1455,q.z-WO.y))-.15,rw-.0521),-.0105-q.y),1.6));
 return U(r,vec2(max(max(length(vec3(q.x,q.y+.0296,q.z-TW.y))-.0196,rt-.0166),-.0265-q.y),1.8));}
// on a desk: two bent steel straps, like a C open to the front. On the floor: a pole.
vec2 stand(vec3 p,vec3 s){bool on=onDesk(s);float z=on?uZ:0.,t=s.z-.1165,H=t-z;if(H<.006)return vec2(9.,5.);vec3 q=loc(p,s);q.y+=.097;q.z=p.z;
 if(on&&H>.05&&H<.45){vec2 u=vec2(q.y-.03,q.z-(z+t)*.5);u.x-=u.y*-.16;vec2 e=vec2(.125,H*.5-.0017);float k=min(.032,H*.3);vec2 m=abs(u)-e+k;float d=abs(length(max(m,0.))+min(max(m.x,m.y),0.)-k)-.0017;d=max(d,u.x-mix(.115,.02,step(0.,u.y)));return vec2(max(d,abs(abs(q.x)-.046)-.021)*.95,5.5);}
 float d=H>.03?cy(q-vec3(0,0,(z+t)*.5),.013,H*.5,.002):9.,k=z>.1?1.:1.7;
 d=min(d,bx(q-vec3(0,0,z+.004),vec3(.075*k,.09*k,.004),.003));return vec2(min(d,bx(q-vec3(0,0,t-.004),vec3(.07,.085,.004),.003)),5.);}
// punched steel: a honeycomb of round holes. Too small to see from far away, so it fades to its average there.
float mesh(vec2 p,float c,float fp){p/=c;vec2 r=vec2(1.,1.732),h=r*.5,a=mod(p,r)-h,b=mod(p-h,r)-h;float d=sqrt(min(dot(a,a),dot(b,b))),w=fp/c;return mix(smoothstep(.405-w*.6,.405+w*.6,d),.42,smoothstep(.35,.8,w));}

#ifdef FULL
vec2 item(vec3 p,int i){vec3 q=p-uO[i].xyz,h=uX[i].xyz;float t=uO[i].w,r=uX[i].w;vec2 f=r<.5?vec2(0,1):r<1.5?vec2(1,0):r<2.5?vec2(0,-1):vec2(-1,0);q=vec3(dot(q.xy,vec2(f.y,-f.x)),dot(q.xy,f),q.z);float b=bx(q,h,0.);if(b>.1)return vec2(b,17.);
 if(t<2.5||t>6.5)return vec2(bx(q,h,min(.018,min(h.y,h.z)*.8)),17.);
 float z=q.z+h.z;
 if(t<3.5){float a=min(.1,h.x*.25),s=h.z*.95;float d=bx(vec3(q.x,q.y,z-s*.55),vec3(h.x,h.y,s*.45),.03);d=min(d,bx(vec3(q.x,q.y+h.y-.1,z-h.z-.03),vec3(h.x,.1,h.z-.03),.05));d=min(d,bx(vec3(abs(q.x)-h.x+a,q.y,z-h.z*.68),vec3(a,h.y,h.z*.62),.04));float cw=(h.x-2.*a)*.5;d=min(d,bx(vec3(abs(q.x)-cw,q.y-.08,z-s-.05),vec3(cw-.006,h.y-.1,.07),.045));return vec2(d,16.);}
 if(t<4.5){vec2 d=vec2(bx(vec3(q.x,q.y,z-h.z*.45),vec3(h.x,h.y,h.z*.4),.02),4.);d=U(d,vec2(bx(vec3(q.x,q.y+h.y-.025,z-h.z),vec3(h.x,.025,h.z),.015),4.));d=U(d,vec2(bx(vec3(q.x,q.y-.03,z-h.z*1.2),vec3(h.x-.02,h.y-.05,h.z*.42),.07),18.));d=U(d,vec2(bx(vec3(abs(q.x)-h.x*.5,q.y+h.y-.3,z-h.z*1.68),vec3(h.x*.42,.18,.06),.055),14.));return d;}
 if(t<5.5){float n=max(2.,floor(h.z*2./.36)),c=(h.z*2.-.03)/n;float o=bx(q,h,.004);vec3 e=vec3(q.x,q.y-.03,mod(z-.03,c)-c*.5+.0);float hole=bx(e,vec3(h.x-.022,h.y,c*.5-.011),.002);vec2 d=vec2(max(o,-hole),4.);float k=floor((z-.03)/c),bn=floor(q.x/.034),hv=fract(sin(bn*12.98+k*78.2)*4375.5);if(k>=0.&&k<n&&hv>.18&&abs(q.x)<h.x-.05){vec3 bk=vec3(q.x-(bn+.5)*.034,q.y+.015,mod(z-.03,c)-.011-(c*.28+hv*c*.12));d=U(d,vec2(bx(bk,vec3(.0145,h.y*.62,c*.28+hv*c*.12),.002)*.8,19.));}return d;}
 float o=bx(vec3(q.x,q.y,z-h.z-.03),vec3(h.x,h.y,h.z-.03),.01);float nd=max(1.,floor(h.x*2./.45+.5)),cw=h.x*2./nd,gx=abs(mod(q.x+h.x,cw)-cw*.5);o=max(o,-max(max(cw*.5-.003-gx,h.y-.008-q.y),-(h.z-.05-abs(q.z-.03))));vec2 d=vec2(o,10.);return U(d,vec2(bx(vec3(abs(q.x)-h.x+.05,abs(q.y)-h.y+.05,z-.03),vec3(.015,.015,.03),.002),5.));}
#endif
vec2 map(vec3 p){vec2 r=U(spk(p,uL),spk(p,uR));r=U(r,stand(p,uL));r=U(r,stand(p,uR));
 float hd=(uD.z-uD.y)*.5,my=(uD.y+uD.z)*.5;vec3 q=p-vec3(uD.x,my,0),w=p;w.z-=uZ-.755;float lh=(uZ-.035)*.5;
 r=U(r,vec2(bx(q-vec3(0,0,uZ-.0175),vec3(uD.w,hd,.0175),.008),4.));
 vec3 g=vec3(abs(q.x)-uD.w+.1,abs(q.y)-hd+.08,q.z);r=U(r,vec2(min(bx(g-vec3(0,0,lh),vec3(.022,.022,lh),.006),bx(vec3(g.x,q.y,q.z-.015),vec3(.022,hd-.03,.015),.006)),5.));
 float dz=bx(q-vec3(0,0,uZ+.2),vec3(uD.w,hd,.36),.0);if(dz<.25){
  if(uM>.1){vec3 m=w-vec3(uD.x,uD.y+.17,1.075);r=U(r,vec2(bx(m,vec3(uM,.011,uM*.58),.008),6.));r=U(r,vec2(min(bx(m-vec3(0,-.03,-.17),vec3(.03,.012,.155),.006),bx(m-vec3(0,.0,-.316),vec3(.12,.085,.004),.003)),5.));}
  vec3 k=w-vec3(uD.x,uD.z-.17,.755);r=U(r,vec2(bx(k-vec3(.06,.0,.0015),vec3(.40,.14,.0015),.001),12.));r=U(r,vec2(bx(k-vec3(-.07,0,.012),vec3(.17,.062,.009),.005),8.));
  vec3 u=(k-vec3(.27,.01,.012))/vec3(.031,.052,.02);r=U(r,vec2((length(u)-1.)*.018,14.));
  vec3 n=w-vec3(uD.x-.445,uD.z-.19,.781);r=U(r,vec2(bx(n,vec3(.095,.07,.023),.004),13.));n.x-=clamp(round(n.x/.034),-2.,2.)*.034;r=U(r,vec2(length(n-vec3(0,.072,0))-.0095,3.));
  vec3 c=w-vec3(uD.x+uD.w-.2,uD.z-.15,.8);float mug=max(cy(c,.04,.045,.004),-cy(c-vec3(0,0,.012),.035,.045,.002));r=U(r,vec2(mug,14.));
  }
 
#ifdef FULL
 for(int i=0;i<uI;i++)r=U(r,item(p,i));
#endif

 vec3 h=p-uS;
#ifdef FULL
 if(uG<.5)
#endif
 return U(r,vec2(bx(p-vec3(uD.x,uD.z+.45,.004),vec3(.95,.75,.006),.004),15.));
#ifdef FULL
 if(uG>1.5){float gm=length(vec3(h.x,h.y-.05,max(abs(p.z-uS.z*.5)-uS.z*.5,0.)))-.34;if(gm>.2)r=U(r,vec2(gm,5.));else{
  float zc=uS.z-.035,b=mod(atan(h.y-.1,h.x)+1.0472,2.0944)-1.0472,l=length(h.xy-vec2(0,.1));vec3 k=vec3(l*cos(b),l*sin(b),p.z);float m=cy(vec3(h.x,h.y-.1,p.z-zc*.5-.02),.0085,zc*.5-.02,.002);m=min(m,cy(vec3(h.x,h.y-.1,p.z-zc*.28),.0125,zc*.26,.002));vec3 t=k-vec3(.13,0,.055);m=min(m,length(vec2(t.y,t.z+t.x*.32))+max(abs(t.x)-.13,0.)*.9-.0085);m=min(m,bx(h-vec3(0,.1,-.03),vec3(.013,.016,.02),.006));r=U(r,vec2(m*.9,5.));
  r=U(r,vec2(cy((h-vec3(0,.105,0)).xzy,.0105,.075,.002),3.));r=U(r,vec2(cy((h-vec3(0,.018,0)).xzy,.0042,.022,.001),2.));}
  return U(r,vec2(bx(p-vec3(uD.x,uD.z+.45,.004),vec3(.95,.75,.006),.004),15.));}
 float gb=length(vec3(h.x,h.y-.1,max(abs(p.z-uS.z*.55)-uS.z*.55-.02,0.)))-.42;if(gb>.2)r=U(r,vec2(gb,11.));else{
  float hh=(length(h/vec3(.074,.093,.112))-1.)*.07;hh=sm(hh,(length((h-vec3(0,-.022,-.055))/vec3(.054,.070,.078))-1.)*.052,.03);hh=sm(hh,cy(h-vec3(0,.02,-.15),.046,.07,.01),.03);
  float top=uS.z-.3,mid=(top+.52)*.5,hf=max((top-.52)*.5,.05);float bd=sm((length((h-vec3(0,.035,-.285))/vec3(.225,.1,.085))-1.)*.08,bx(vec3(h.x,h.y-.045,p.z-mid),vec3(.15,.088,hf),.08),.07);r=U(r,vec2(sm(hh,bd,.04)*.9,11.));
  vec3 q=vec3(h.x,h.y-.06,p.z);float ch=min(bx(q-vec3(0,-.02,.455),vec3(.24,.24,.034),.03),bx(vec3(q.x,q.y-.2+q.x*q.x*1.1,q.z-.83),vec3(.215,.022,.23),.02)*.85);r=U(r,vec2(ch,16.));
  float a=mod(atan(q.y,q.x)+.6283,1.25664)-.6283,l=length(q.xy);vec3 k=vec3(l*cos(a),l*sin(a),q.z);float mt=min(cy(q-vec3(0,0,.25),.026,.19,.004),bx(k-vec3(.15,0,.075),vec3(.15,.018,.013),.01));mt=min(mt,bx(q-vec3(0,.215,.55),vec3(.03,.012,.13),.01));mt=min(mt,length(k-vec3(.285,0,.034))-.03);r=U(r,vec2(mt,5.));}
 return U(r,vec2(bx(p-vec3(uD.x,uD.z+.45,.004),vec3(.95,.75,.006),.004),15.));
#endif
}
vec2 span(vec3 a,vec3 d){vec3 i=1./(d+vec3(1e-6)),x=(uB0-a)*i,y=(uB1-a)*i,m=min(x,y),M=max(x,y);return vec2(max(max(m.x,m.y),m.z),min(min(M.x,M.y),M.z));}
vec2 march(vec3 a,vec3 d,int n){vec2 s=span(a,d);float t=max(s.x,.004);if(s.y<t)return vec2(-1.);for(int i=0;i<n;i++){vec2 h=map(a+d*t);if(h.x<.0004+.0002*t)return vec2(t,h.y);t+=h.x*.95;if(t>s.y)break;}return vec2(-1.);}
vec3 nor(vec3 p){vec3 n=vec3(0);for(int i=min(0,int(uQ));i<4;i++){vec3 e=.5773*(2.*vec3(((i+3)>>1)&1,(i>>1)&1,i&1)-1.);n+=e*map(p+.0006*e).x;}return normalize(n);}
float shadow(vec3 a,vec3 d){float r=1.,t=.012;vec2 s=span(a,d);if(s.y<0.)return 1.;t=max(t,s.x);for(int i=0;i<34;i++){float h=map(a+d*t).x;r=min(r,9.*h/t);t+=clamp(h,.008,.16);if(r<.005||t>s.y)break;}r=clamp(r,0.,1.);return r*r*(3.-2.*r);}
float ao(vec3 p,vec3 n){float r=0.,k=1.;for(int i=min(0,int(uQ));i<5;i++){float h=.008+.055*float(i);r+=(h-map(p+n*h).x)*k;k*=.72;}return clamp(1.-2.4*r,0.,1.);}
float hs(vec2 p){return fract(sin(dot(p,vec2(41.3,289.1)))*43758.5);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hs(i),hs(i+vec2(1,0)),f.x),mix(hs(i+vec2(0,1)),hs(i+vec2(1,1)),f.x),f.y);}
vec3 wood(vec2 p,vec3 a,vec3 b){float g=ns(vec2(p.x*3.,p.y*46.))*.55+ns(vec2(p.x*9.,p.y*150.))*.3+ns(p*2.5)*.35;return mix(a,b,clamp(g,0.,1.));}
struct Hit{float t,id;vec3 n;};
Hit scene(vec3 a,vec3 d,int n){vec2 m=march(a,d,n);Hit h=Hit(m.x>0.?m.x:1e9,m.x>0.?m.y:0.,vec3(0));vec3 lo=vec3(0),hi=uRoom;
 for(int k=0;k<6;k++){vec3 N=k==0?vec3(0,0,1):k==1?vec3(0,1,0):k==2?vec3(1,0,0):k==3?vec3(-1,0,0):k==4?vec3(0,-1,0):vec3(0,0,-1);float c=k==3?-hi.x:k==4?-hi.y:k==5?-hi.z:0.,den=dot(d,N);if(den>-1e-5)continue;float t=(c-dot(a,N))/den;if(t<.002||t>h.t)continue;vec3 p=a+d*t;if(any(lessThan(p,lo-.002))||any(greaterThan(p,hi+.002)))continue;h=Hit(t,k==0?20.:21.,N);}
 return h;}
vec3 shade(vec3 a,vec3 d,Hit h,bool full,out float refl,out vec3 n){refl=0.;n=h.n;if(h.id<.5)return uBg*.55;vec3 p=a+d*h.t;if(h.id<19.7)n=nor(p);vec3 al=vec3(.5),em=vec3(0);float ro=.6,sp=.04,id=h.id;
 if(id<1.95){bool L=distance(p,uL)<distance(p,uR);vec3 q=loc(p,L?uL:uR);float lit=L?uW.x:uW.y,fp=h.t/uV.x,rw=length(q.xz-WO),rt=length(q.xz-TW);vec3 body=mix(vec3(.64,.605,.545),vec3(.060,.062,.068),uT);
   if(id<1.5){al=body;ro=.44;sp=.045;
    if(q.y>-.09&&abs(q.x)<.07&&q.z<-.058&&rw>.0605&&q.z>-.102)al*=mix(1.,.012,smoothstep(-.010,-.030,q.y));
    if(rw<.0532&&q.y<-.0052)al*=.16;if(rt<.0179&&q.y<-.0175)al*=.12;
    al*=mix(1.,.45,smoothstep(.0009+fp,.0002,abs(q.y+.0255))*step(q.y,-.012));
    if(q.y>-.009){vec2 k=abs(q.xz-LG)/vec2(.0092,.0126);float m=k.x+k.y,w=fp/.0092;em=vec3(.95,.97,1.)*lit*.22*exp(-max(m-1.,0.)*2.2);if(m<1.+w){float f=1.-.75*smoothstep(.05+w,.02,abs(m-.80)),x=(q.x-LG.x)/.0092,z=(q.z-LG.y)/.0126;if(m<.68)f*=1.-.6*step(.5,fract(z*4.5+.25))*step(abs(x),.24)*smoothstep(.5,.15,w)-.25*smoothstep(.15,.5,w);
      float in_=smoothstep(1.+w,1.-w,m);al=mix(al,vec3(.55),in_);em=mix(em,vec3(1.,1.02,1.06)*(.04+2.6*lit)*f,in_);}}
   }else{bool W=id<1.7;vec2 g=W?q.xz-WO:q.xz-TW;float s=mesh(g,W?.00235:.00135,fp*(W?1.:1.));float r=length(g);
    // through the holes: the cone and its dust cap, or the tweeter's dome
    float in_=W?.018+.035*smoothstep(.046,.020,r)+.05*smoothstep(.0165,.0135,r)+.03*smoothstep(.0025,.0,abs(r-.045)):.05+.06*smoothstep(.012,.002,r);
    al=mix(vec3(in_),mix(vec3(.82,.80,.75),vec3(.055),uT),s);ro=mix(.7,.36,s);sp=mix(.02,.30,s);if(r>(W?.0503:.0158))al*=.55;}}
 else if(id<2.5){al=vec3(.018);ro=.35;}else if(id<3.5){al=vec3(.5,.5,.53);ro=.25;sp=.6;}
 else if(id<4.5){al=wood(p.xy,vec3(.060,.024,.013),vec3(.215,.098,.048));ro=.38;refl=.12;}
 else if(id<5.2){al=vec3(.022);ro=.4;sp=.08;}
 else if(id<5.7){al=vec3(.020,.020,.022);ro=.52;sp=.07;}
 else if(id<6.5){al=vec3(.02);ro=.3;vec3 m=p-vec3(uD.x,uD.y+.17,uZ+.32);if(n.y>.9&&abs(m.x)<uM-.008&&abs(m.z)<uM*.58-.008){vec2 s=vec2(m.x/uM,m.z/(uM*.58));vec3 c=mix(uP*.10,uP*.42,smoothstep(-1.,1.,s.y+s.x*.5))+vec3(.012,.008,.02);
   vec2 gr=abs(fract(s*vec2(5.,3.))-.5);c+=smoothstep(.485,.5,max(gr.x,gr.y))*.035;float ix=clamp(s.x*.5+.5,0.,1.)*30.999;int a0=int(ix);float fr=ix-float(a0),f=mix(uE[a0],uE[a0+1],fr),sl=(uE[a0+1]-uE[a0])*15.5,y=s.y+.08-f,m1=mix(uF[a0],uF[a0+1],fr),sm1=(uF[a0+1]-uF[a0])*15.5;float yb=s.y+.08;
   c+=uP*.45*step(0.,yb*sign(f))*step(abs(yb),abs(f));if(uF[0]>-8.)c=mix(c,uP*.9+.25,.75*smoothstep(.022,.008,abs(yb-m1)/sqrt(1.+sm1*sm1*.33)));c=mix(c,vec3(1.05),smoothstep(.028,.012,abs(y)/sqrt(1.+sl*sl*.33)));al=vec3(0);em=c*1.5;refl=.05;}}
 else if(id<8.5){vec3 k=p-vec3(uD.x-.07,uD.z-.17,uZ);al=vec3(.045);vec2 g=abs(fract(k.xy/vec2(.0212,.0207)+vec2(.5,.5))-.5);if(n.z>.8&&abs(k.x)<.16&&abs(k.y)<.052){float e=smoothstep(.40,.46,max(g.x,g.y));al=mix(vec3(.16,.16,.175),vec3(.01),e);em=uP*e*.35;}}
 else if(id<10.5){al=vec3(.62,.58,.55);ro=.7;}
 else if(id<11.5){al=mix(vec3(.75),uP,.12);ro=.35;em=uP*.35*pow(1.-max(dot(n,-d),0.),3.);}
 else if(id<12.5){al=vec3(.03,.03,.034);ro=.85;}
 else if(id<13.5){al=vec3(.03);ro=.3;sp=.2;vec3 m=p-vec3(uD.x-.445,uD.z-.19,uZ+.026);if(m.y>.068&&length(m.xz-vec2(.083,.012))<.003)em=vec3(.1,2.,.5);}
 else if(id<14.5){al=vec3(.7,.69,.68);ro=.25;}
 else if(id<15.5){float w=ns(p.xy*vec2(180.,180.))*.4+.8;vec2 r=abs(p.xy-vec2(uD.x,uD.z+.45));al=mix(uP,vec3(.35),.72)*.16*w;if(r.x>.88&&r.x<.895&&r.y<.695||r.y>.68&&r.y<.695&&r.x<.895)al*=3.;ro=1.;}
 else if(id<16.5){al=mix(vec3(.045),uP,.06)*(.85+.3*ns(p.xz*260.));ro=.9;}
 else if(id<17.5){float w=ns(p.xz*vec2(230.,230.)+p.y*190.);al=mix(vec3(.26,.27,.30),uP,.14)*(.7+.5*w);ro=.95;}
 else if(id<18.5){al=mix(vec3(.34),uP,.3)*(.85+.25*ns(p.xy*22.));ro=.9;}
 else if(id<19.5){float a=hs(floor(p.xy*vec2(29.4))+floor(p.z*2.8));al=a<.3?vec3(.45,.40,.33):a<.55?vec3(.10,.14,.24):a<.75?vec3(.30,.10,.08):a<.9?vec3(.07,.17,.14):vec3(.6);ro=.7;}
 else if(id<20.5){vec2 q=p.yx;float row=floor(q.y/.14);q.x+=hs(vec2(row,3.))*2.;float pl=floor(q.x/1.5);float v=hs(vec2(row,pl));al=wood(q+v*9.,vec3(.20,.125,.075),vec3(.42,.29,.185))*(.75+.4*v);vec2 e=vec2(fract(q.x/1.5)*1.5,fract(q.y/.14)*.14);al*=mix(.35,1.,smoothstep(0.,.003,min(e.x,min(e.y,.14-e.y))));ro=.42;refl=.10;
   if(uN.x+uN.y+uN.z>0.){float m=abs(cos(uN.x*3.14159*p.x/uRoom.x)*cos(uN.y*3.14159*p.y/uRoom.y));al=mix(al*.35,uP,m*.75);em=uP*m*m*.55;}}
 else{al=uBg*1.5+.05;ro=.95;vec2 w=abs(n.x)>.5?p.yz:p.xz;al*=.97+.05*ns(w*40.);if(p.z<.09)al=mix(al,vec3(.75),.6);}
 vec3 l=normalize(vec3(-.5,.62,1.05)),l2=normalize(vec3(.8,.5,.6)),v=-d,hv=normalize(l+v);float sh=full?shadow(p+n*.003,l):.75,oc=full?ao(p,n):.8;
 float nl=max(dot(n,l),0.),nv=max(dot(n,v),.02),nh=max(dot(n,hv),0.),aa=ro*ro,dg=nh*nh*(aa*aa-1.)+1.,D=aa*aa/(3.1416*dg*dg),F=sp+(1.-sp)*pow(1.-max(dot(hv,v),0.),5.);
 vec3 c=al*(nl*sh*uK+max(dot(n,l2),0.)*vec3(.35,.38,.5)*oc*uJ+uJ*oc*mix(vec3(.20,.16,.18),vec3(.55,.55,.62),.5+.5*n.z));
 c+=nl*sh*min(D*F*.25/max(nl*.5+nv*.5,.1),6.)*uK*.65;c+=oc*pow(1.-nv,5.)*(1.-ro)*.35*uJ;
 float gx=max(abs(p.x-uD.x)-uD.w*.9,0.);vec3 gp=vec3(gx,p.y-max(uD.y-.02,.03),p.z-uZ+.035);float gd=length(gp);if(h.id>19.7||p.y<uD.y+.4)c+=(al*.8+.02)*uP*max(.25,.0+dot(n,normalize(vec3(0,-gp.y,-gp.z)+1e-4)))*1.5/(1.+22.*gd*gd)*(h.id>19.7&&h.n.y>.5?2.2:.6);
 if(uM>.1){vec3 m=vec3(uD.x,uD.y+.19,uZ+.315)-p;float md=dot(m,m);c+=al*uP*max(dot(n,normalize(m)),0.)*.09/(md+.04)*step(uD.y+.18,p.y);}
 refl*=mix(.6,6.,pow(1.-nv,4.));return c+em;}
vec3 ray(float dp,vec2 s){float A=dp-uV.w,B=s.y*dp,x=s.x*dp,u=A*uA.z+B*uA.w,Z=-A*uA.w+B*uA.z;return uC+vec3(x*uA.x-u*uA.y,-(x*uA.y+u*uA.x),Z);}
void main(){vec2 px=vec2(gl_FragCoord.x,uH.y-gl_FragCoord.y),s=vec2(px.x-uV.y,uV.z-px.y)/uV.x;vec3 a=ray(0.,s),d=normalize(ray(1.,s)-a);vec3 c=vec3(0),n;float w=1.,rf;int N=uQ>.5?2:1;
 for(int b=0;b<N;b++){Hit h=scene(a,d,b==0?110:48);vec3 e=shade(a,d,h,b==0,rf,n);if(b==0){c=e;w=clamp(rf,0.,.6);if(w<.01||N<2)break;a=a+d*h.t+n*.004;d=reflect(d,n);}else c=mix(c,e,w);}
 c*=1.05;c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14);c=pow(clamp(c,0.,1.),vec3(1./2.2));vec2 q=gl_FragCoord.xy/uH-.5;c*=1.-.38*dot(q,q);o=vec4(c+(hs(gl_FragCoord.xy)-.5)/255.,1.);}
