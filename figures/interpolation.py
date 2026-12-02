"""Shape preserving cubic Hermite interpolation using NumPy only."""
import numpy as np

def PchipInterpolator(x,y):
    x=np.asarray(x,dtype=float)
    y=np.asarray(y,dtype=float)
    widths=np.diff(x)
    if len(x)<2 or len(x)!=len(y) or np.any(widths<=0):
        raise ValueError('Interpolation requires paired values and increasing sample locations.')
    delta=np.diff(y)/widths
    slopes=np.zeros(len(y))
    if len(x)==2:
        slopes[:]=delta[0]
    else:
        for i in range(1,len(y)-1):
            if delta[i-1]*delta[i]>0:
                w1=2*widths[i]+widths[i-1]
                w2=widths[i]+2*widths[i-1]
                slopes[i]=(w1+w2)/(w1/delta[i-1]+w2/delta[i])
        for idx,h0,h1,d0,d1 in [(0,widths[0],widths[1],delta[0],delta[1]),(-1,widths[-1],widths[-2],delta[-1],delta[-2])]:
            value=((2*h0+h1)*d0-h0*d1)/(h0+h1)
            if np.sign(value)!=np.sign(d0):
                value=0
            elif np.sign(d0)!=np.sign(d1) and abs(value)>abs(3*d0):
                value=3*d0
            slopes[idx]=value
    def evaluate(xx):
        xx=np.asarray(xx,dtype=float)
        j=np.clip(np.searchsorted(x,xx,side='right')-1,0,len(y)-2)
        t=(xx-x[j])/widths[j]
        return (2*t**3-3*t**2+1)*y[j]+(t**3-2*t**2+t)*widths[j]*slopes[j]+(-2*t**3+3*t**2)*y[j+1]+(t**3-t**2)*widths[j]*slopes[j+1]
    return evaluate
