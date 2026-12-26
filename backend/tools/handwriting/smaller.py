"""Weights are stored in half the space and unpacked when the model is loaded. The calculation itself stays the same."""
import sys, numpy as np, onnx
from onnx import numpy_helper, helper, TensorProto
for p in sys.argv[1:]:
    m=onnx.load(p); g=m.graph; new=[]; casts=[]
    for t in g.initializer:
        a=numpy_helper.to_array(t) if t.data_type==TensorProto.FLOAT else None
        if a is None or a.size<2000 or np.abs(a).max()>6e4: new.append(t); continue
        new.append(numpy_helper.from_array(a.astype(np.float16),t.name+"_half")); casts.append(helper.make_node("Cast",[t.name+"_half"],[t.name],to=TensorProto.FLOAT,name="unpack_"+t.name))
    nodes=list(g.node); del g.initializer[:]; g.initializer.extend(new); del g.node[:]; g.node.extend(casts+nodes)
    names={c.output[0] for c in casts}; keep=[i for i in g.input if i.name not in names]; del g.input[:]; g.input.extend(keep)
    onnx.checker.check_model(m); onnx.save(m,p); print(p,len(casts))
