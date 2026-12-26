"""Turns the published CALText checkpoint into two ONNX files. Put the path of the checkpoint below. GPL-3.0, like CALText."""
import numpy as np, tensorflow as tf, tf2onnx, onnx
r=tf.train.load_checkpoint("/tmp/dl/cal/cp-0045-25.278371.ckpt"); g=lambda n: tf.constant(r.get_tensor(n))
def name(base,i): return base if i==0 else f"{base}_{i}"
def enc(x):
    n=[0]
    def cbr(x,stride,pad):
        i=n[0]; n[0]+=1
        x=tf.nn.conv2d(x,g(name("conv2d",i)+"/kernel"),stride,pad); b=name("batch_normalization",i)
        x=tf.nn.batch_normalization(x,g(b+"/moving_mean"),g(b+"/moving_variance"),g(b+"/beta"),g(b+"/gamma"),1e-4)
        return tf.nn.relu(x)
    x=cbr(x[...,None],2,"SAME"); x=tf.nn.max_pool2d(x,2,2,"SAME"); out=x
    for i in range(3):
        for j in range(16):
            y=cbr(cbr(out,1,"VALID"),1,"SAME"); out=tf.concat([out,y],3)
        if i<2: out=tf.nn.avg_pool2d(cbr(out,1,"VALID"),2,2,"SAME")
    h0=tf.tanh(tf.tensordot(tf.reduce_mean(out,[1,2]),g("Wa2h"),1)+g("ba2h"))
    return out, tf.tensordot(out,g("U_a"),1)+g("U_a_b"), h0
D=256; WN={k:r.get_tensor(k) for k in "W_yz_yr b_yz_yr U_hz_hr W_yh b_yh U_rh U_hz_hr_nl b_hz_hr_nl W_c_z_r U_rh_nl b_rh_nl W_c_h_nl U_f U_f_b W_a W_a_b V_a V_a_b alpha_past_filter Wc bc Wh bh Wy by Wo bo embed".split()}
def step(y,h,past,ann,ann2):
    W={k:tf.constant(v) for k,v in WN.items()}
    first=tf.cast(y>=0,tf.float32)[:,None]
    e=tf.gather(W["embed"],tf.maximum(y,0))*first; T=lambda a,b: tf.matmul(a,W[b])
    zr=tf.sigmoid(T(e,"W_yz_yr")+W["b_yz_yr"]+T(h,"U_hz_hr")); r1,z1=zr[:,:D],zr[:,D:]
    p=tf.tanh(T(h,"U_rh")*r1+T(e,"W_yh")+W["b_yh"]); p=z1*h+(1-z1)*p
    F=tf.nn.conv2d(past[...,None],W["alpha_past_filter"],1,"SAME")
    cov=tf.tensordot(F,W["U_f"],1)+W["U_f_b"]; s=(T(p,"W_a")+W["W_a_b"])[:,None,None,:]
    ev=tf.squeeze(tf.tensordot(tf.tanh(cov+ann2+s),W["V_a"],1)+W["V_a_b"],3)
    a=tf.exp(ev-tf.reduce_max(ev,[1,2],keepdims=True)); a=a/tf.reduce_sum(a,[1,2],keepdims=True); past=past+a
    c=tf.reduce_sum(ann*a[...,None],[1,2])
    zr=tf.sigmoid(T(p,"U_hz_hr_nl")+W["b_hz_hr_nl"]+T(c,"W_c_z_r")); r2,z2=zr[:,:D],zr[:,D:]
    q=tf.tanh(T(p,"U_rh_nl")*r2+W["b_rh_nl"]+T(c,"W_c_h_nl")); h=z2*p+(1-z2)*q
    l=T(e,"Wy")+W["by"]+T(c,"Wc")+W["bc"]+T(h,"Wh")+W["bh"]; l=tf.reduce_max(tf.reshape(l,[-1,128,2]),2)
    return tf.nn.log_softmax(T(l,"Wo")+W["bo"]), h, past, a
s=tf.TensorSpec
e_m,_=tf2onnx.convert.from_function(tf.function(enc),[s([None,100,800],tf.float32,name="x")],opset=17,output_path="see.onnx")
d_m,_=tf2onnx.convert.from_function(tf.function(step),[s([None],tf.int64,name="y"),s([None,256],tf.float32,name="h"),s([None,None,None],tf.float32,name="past"),s([None,None,None,684],tf.float32,name="ann"),s([None,None,None,512],tf.float32,name="ann2")],opset=17,output_path="write.onnx")
print([ (o.name) for o in e_m.graph.output],[o.name for o in d_m.graph.output])
