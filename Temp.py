st = [[1, 2.5], [2, 5], [3, 5], [5, 6], [7, 9]]
n = len(st);c=0
t=0;i=0

while i < n:
    f = st[i][0]
    s = st[i][1]
    if f >= t:
        c += 1
    t = s
    i += 1
print(c)