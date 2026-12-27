# What mSkip uses from others

mSkip's own code is under the MIT license in `LICENSE`. Its Docker image also contains the programs below, unchanged. None of their code is in this repository.

| Part | Used for | License |
|---|---|---|
| [pycommflag](https://github.com/b-pass/pycommflag) and its trained model | Measuring picture and sound, and the first guess | MIT, below. Its file `extern/ina_sidekit.py` is from SIDEKIT, under LGPL 3 or later |
| [inaSpeechSegmenter](https://github.com/ina-foss/inaSpeechSegmenter)'s model | Telling speech, music and noise apart | MIT, copyright 2018 Ina (David Doukhan) |
| [TensorFlow](https://github.com/tensorflow/tensorflow), [Keras](https://github.com/keras-team/keras) | Running the models | Apache 2.0 |
| [PyAV](https://github.com/PyAV-Org/PyAV), with FFmpeg inside | Reading the recordings | BSD 3-Clause; FFmpeg has its own licenses, LGPL or GPL |
| NumPy, SciPy, scikit-image, Pillow, zxing-cpp | Calculations and pictures | Their own open licenses, in the image beside each package |

## pycommflag

MIT License

Copyright (c) 2023 b-pass

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
