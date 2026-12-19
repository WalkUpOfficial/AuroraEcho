# C++专项知识点

## 1.头文件：`<cstdlib>` 整数绝对值 `abs()`

```
#include <cstdlib>
```

- 功能：计算 **int 整型** 数字的绝对值
- 语法：`abs(整型表达式)`

```
int diff = abs(num - m);
if(diff <= X)
{
    cnt++;
}
```

> 适用题目：统计误差范围内的数
> ⚠ abs只处理int；浮点数绝对值要使用`<cmath>`里的fabs()

---

## 2.头文件：`<algorithm>` sort / reverse

```
#include <algorithm>
```

### 2.1 sort 排序

- 语法：`sort(数组首地址, 数组末地址)`，左闭右开区间！默认升序（从小到大）

```
int odd[5] = {3,7,13,11,47};
sort(odd, odd + 5); //升序
```

- 降序写法，传入比较器 `greater<int>()`

```
sort(odd, odd+5, greater<int>()); //从大到小
```

### 2.2 reverse 反转

- 语法：`reverse(首地址,末地址)`
- reverse只颠倒现有元素位置，**不会做大小排序**！

```
int even[5]={4,12,0,34,98};
reverse(even, even+5);
```

> 📌整数奇偶排序考点
>
> 2. 奇数数组：`sort( , greater<int>())` 实现降序
> 4. 偶数数组禁止sort，会破坏输入原始顺序，只能reverse逆序

---

## 3.头文件：`<iomanip>` 浮点数格式化输出

```
#include <iomanip>
```

- `fixed`：开启固定小数模式
- `setprecision(k)`：保留k位小数

```
cout << fixed << setprecision(2) << result;
```

### ⚠超级高频坑：整数除法

```
int same = 4, total =9;
double ans = same / total;        //❌ <font color="red">int/int整数除法，直接舍弃小数，结果为0</font>
double ans = 1.0 * same / total;  //✅ 1.0转为浮点运算
double percent = ans * 100;
```

> 适用题目：图像相似度计算百分比

---

## 4.数组语法（内置，不需要额外头文件）

### 4.1 一维数组

```
int arr[100];
```

- 默认下标从 `0` 开始
- 做题技巧：想要下标从1，数组开大，如 `int arr[101];`，下标0位置闲置不用
- 计数套路：定义`int cnt=0;`，满足条件执行`cnt++`，最后输出cnt。

### 4.2 二维数组（矩阵，鞍点、图像相似度）

```
int mat[7][7]; //5*5矩阵，使用下标1~5
```

- `mat[i][j]`：`i代表行`，`j代表列`
- 双层循环读矩阵

```
for(int i = 1; i <=5; i++)
{
    for(int j =1; j <=5; j++)
    {
        cin >> mat[i][j];
    }
}
```

#### 算法：查找一行的最大值

> 思路：先假设本行第一个元素是最大值，遍历后面元素，更新最大值+记录列号

```
int maxVal = mat[i][1];
int colPos = 1; //记录最大值所在列
for(int j = 2; j <=5; j++)
{
    if(mat[i][j] > maxVal)
    {
        maxVal = mat[i][j];
        colPos = j;
    }
}
```

> 拿到行最大值之后，还要遍历整列，判断该数字是否为本列最小值

---

## 5. bool布尔类型（内置，无需头文件）

- 只有两个取值：`true`(真)、`false`(假)
- 经典用途：标记**是否找到目标**（鞍点题目）

```
bool found = false; // <font color="red">初始一定要设为false，假设没有找到</font>

if(满足鞍点条件)
{
    found = true;
}

if(found == false)
{
    cout << "not found" << endl;
}
```

## 6. break关键字（内置）

> break仅仅跳出**当前这一层循环**，不会跳出外层循环！

鞍点示例代码片段：

```
bool isColMin = true;
for(int x = 1; x <=5; x++)
{
    if( mat[x][colPos] < maxVal )
    {
        isColMin = false;
        break; //只跳出内层列循环
    }
}
```

## 7.三大真题核心算法逻辑

### 7.1 鞍点算法

> 鞍点定义：该元素 是本行最大值，同时为本列最小值

2. 读取5×5矩阵，下标从1；

4. 遍历每一行：

   - 找出该行最大值，记录数值、所在列；
   - 遍历该列，判断这个最大值是否是列最小；
   - 如果满足条件，输出行、列、值，标记`found=true`；

6. 循环全部结束，`found==false`输出`not found`。

### 7.2 图像相似度算法

2. 读入行数m，列数n；
4. 读第一个m*n矩阵；
6. 读第二个m*n矩阵；
8. 双重循环逐个对比对应位置像素，相同则`same++`；
10. 计算公式：`相似度 = 1.0 * same / (m * n) * 100`；
12. `fixed + setprecision(2)`输出百分比。

### 7.3 整数奇偶排序算法

2. 读取10个整数；
4. 遍历，奇数存入奇数数组、偶数存入偶数数组，保留原始输入顺序；
6. 奇数数组使用`sort(...,greater<int>())`降序；
8. 偶数数组**不排序**，做逆序；
10. 先输出全部奇数，再输出逆序后的偶数。

## 🚩汇总红色标记易错清单

2. sort左闭右开；降序忘记写greater<int>()
4. 偶数不能sort，会破坏原始输入顺序，只能reverse
6. 整数除法忘记乘1.0，结果直接变成0
8. 下标0、1混淆，输出行列号出错
10. break只跳出内层循环，不能终止外层循环
12. bool标记初始值要赋值false
14. abs处理int，浮点数请用fabs()

需要我给你其中任意一题，写一份完整、不带万能头、带注释的示例代码吗？
