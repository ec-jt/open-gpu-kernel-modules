#include <cuda_runtime.h>
#include <cublas_v2.h>
#include <cmath>
#include <vector>
#include <random>
#include <algorithm>
#include <cstring>
constexpr int I=784,H=1024,O=10,B=500,N=70000;
static float *base,*x,*a,*b,*z,*y,*err;
static unsigned char *images,*labels;
static int *score;
static cublasHandle_t h;
#define C(expr) do { int rc=(expr); if(rc) return rc; }while(0)
#define L(expr) do { int rc=(expr); if(rc) return 10000+rc; }while(0)
__global__ void norm(const unsigned char *u,float *xx){
 int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<N*I)xx[i]=u[i]*(1.0f/255);
}
__global__ void relu(float *zz){
 int i=blockIdx.x*blockDim.x+threadIdx.x;zz[i]=fmaxf(0,zz[i]);
}
__global__ void grad(float *e,const float *zz){
 int i=blockIdx.x*blockDim.x+threadIdx.x;if(zz[i]<=0)e[i]=0;
}
__global__ void softmax(float *q,const unsigned char *t,int *out,bool test){
 int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=B)return;
 float *v=q+O*i;int best=0;
 for(int j=0;j<O;j++){if(!isfinite(v[j])){atomicAdd(out+1,1);return;} if(v[j]>v[best])best=j;}
 if(test){if(best==t[i])atomicAdd(out,1);return;}
 float m=v[best],s=0;
 for(int j=0;j<O;j++){v[j]=expf(v[j]-m);s+=v[j];}
 for(int j=0;j<O;j++)v[j]=v[j]/s-(j==t[i]?1.f:0.f);
}
extern "C" int start_model(const unsigned char *t){
 L(cublasCreate(&h));L(cublasSetMathMode(h,CUBLAS_PEDANTIC_MATH));
 C(cudaMalloc(&base,sizeof(float)*(I*N+H*I+O*H+2*H*B+O*B)));
 C(cudaMalloc(&images,I*N+N));labels=images+I*N;
 C(cudaMalloc(&score,2*sizeof(int)));C(cudaMemcpy(labels,t,N,cudaMemcpyHostToDevice));
 x=base;a=x+I*N;b=a+H*I;z=b+O*H;y=z+H*B;err=y+O*B;
 return 0;
}
extern "C" int epoch(const unsigned char *data,int n,int id,int *metrics){
 C(cudaMemcpy(images,data,I*N,cudaMemcpyHostToDevice));
 norm<<<(N*I+255)/256,256>>>(images,x);
 if(n%16==0){
   std::mt19937 rng(0x1240+id*500000+n);
   std::vector<float> init(H*I+O*H);
   std::normal_distribution<float> normal(0,1);
   for(int j=0;j<(int)init.size();j++)init[j]=normal(rng)*sqrtf(2.f/(j<H*I?I:H));
   C(cudaMemcpy(a,init.data(),init.size()*sizeof(float),cudaMemcpyHostToDevice));
 }
 C(cudaMemset(score,0,sizeof(int)*2));
 float one=1,zero=0,lr=-(n%16<10?.13f:.055f)/B;
 for(int k=0;k<N/B;k++){
   bool test=k>=60000/B;
   int i=B*(test?k:((k*37+n*13)%120));
   L(cublasSgemm(h,CUBLAS_OP_N,CUBLAS_OP_N,H,B,I,&one,a,H,x+I*i,I,&zero,z,H));
   relu<<<H*B/256,256>>>(z);
   L(cublasSgemm(h,CUBLAS_OP_N,CUBLAS_OP_N,O,B,H,&one,b,O,z,H,&zero,y,O));
   softmax<<<2,256>>>(y,labels+i,score,test);
   if(!test){
     L(cublasSgemm(h,CUBLAS_OP_T,CUBLAS_OP_N,H,B,O,&one,b,O,y,O,&zero,err,H));
     grad<<<H*B/256,256>>>(err,z);
     L(cublasSgemm(h,CUBLAS_OP_N,CUBLAS_OP_T,O,H,B,&lr,y,O,z,H,&one,b,O));
     L(cublasSgemm(h,CUBLAS_OP_N,CUBLAS_OP_T,H,I,B,&lr,err,H,x+I*i,I,&one,a,H));
   }
 }
 C(cudaGetLastError());C(cudaDeviceSynchronize());
 C(cudaMemcpy(metrics,score,sizeof(int)*2,cudaMemcpyDeviceToHost));return 0;
}
extern "C" int end_model(){
 L(cublasDestroy(h));C(cudaFree(base));C(cudaFree(images));C(cudaFree(score));C(cudaDeviceSynchronize());return 0;
}
