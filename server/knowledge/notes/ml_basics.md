# Machine learning basics

## Types of learning and the workflow

Supervised learning trains on examples with known answers. Regression predicts a number, such as a price; classification predicts a category, such as spam or not spam. Unsupervised learning finds structure without answers, for example clustering customers or reducing dimensions. Reinforcement learning learns by acting and receiving rewards.

A typical project starts with the question which decision the model should improve and how success is measured. Then collect and examine data, clean it, split it, build a simple baseline, train models, evaluate, examine errors, deploy and monitor. A baseline, such as always predicting the most frequent class or a simple linear model, shows whether a complex model is worth it.

Split into training data for learning, validation data for choosing models and settings, and test data that is used only once at the end. With time-related data, split by time: train on the past and test on the future.

Data leakage means that information that will not be available at prediction time gets into training. Examples are scaling with the mean of all data before splitting, or a column that is filled only after the result is known. Leakage produces excellent test results and a bad model in production. Put all preprocessing into a pipeline that is fitted only on the training data.

## Overfitting, underfitting and regularisation

Overfitting means the model has learned the noise of the training data: very good on the training data, clearly worse on new data. Underfitting means it is too simple and bad on both.

This is the trade-off between bias and variance. High bias comes from assumptions that are too simple. High variance means that the model changes strongly with slightly different training data. Learning curves help to tell them apart: a large gap between training and validation error indicates overfitting; two similarly high errors indicate underfitting.

Against overfitting: more data, data augmentation, a simpler model, regularisation, dropout in neural networks, early stopping when the validation error rises, and ensembles such as random forests. Against underfitting: better features, a more powerful model, less regularisation or longer training.

Regularisation penalises large weights. L2, or ridge, makes all weights smaller but rarely exactly zero. L1, or lasso, can set weights to zero and thereby selects features. The strength is a hyperparameter that is chosen with validation data. Scale features first, because the penalty treats all weights alike.

## Evaluation metrics

Accuracy is the share of correct predictions. It misleads with imbalanced classes: if 1% of transactions are fraud, a model that never reports fraud is 99% accurate and useless.

Precision answers: of the cases reported as positive, how many are really positive? Recall answers: of the really positive cases, how many were found? Raising the decision threshold usually increases precision and lowers recall. F1 is the harmonic mean of the two. Which one matters depends on the cost of errors: in screening for a serious disease, a missed case is worse, so recall counts; in a spam filter, a lost important mail is worse, so precision counts.

A confusion matrix shows all four combinations of prediction and reality. The ROC curve plots the true positive rate against the false positive rate for all thresholds, and the area under it, the AUC, is the probability that a random positive case gets a higher score than a random negative one. With very rare positives, the precision-recall curve is more informative.

For regression, MAE is the average absolute error and easy to explain. RMSE punishes large errors more. R² states the share of the variance that the model explains.

Cross-validation trains and tests on several splits and averages the results, which is more reliable with little data.

## Common models: linear models, trees and ensembles

Linear regression predicts a weighted sum of the features and minimises the squared error. Logistic regression passes such a sum through the sigmoid function and delivers a probability for a class. Both are fast, a good baseline, and easy to explain through their weights.

A decision tree asks a series of questions about features. It chooses splits that make the groups as pure as possible, measured with Gini impurity or entropy. Trees need no scaling and find non-linear relationships, but a deep tree overfits easily.

A random forest trains many trees on random samples of rows and features and averages them. This is called bagging and mainly reduces variance. Gradient boosting, as in XGBoost or LightGBM, trains small trees one after the other, each correcting the remaining errors. Boosting often gives the best results on tabular data but needs more tuning and can overfit.

K-nearest neighbours predicts from the most similar examples: no training, but slow predictions with much data. Support vector machines look for the border with the largest margin, and kernels allow curved borders. Naive Bayes assumes independent features and works surprisingly well for text.

K-means divides points into k clusters by repeatedly assigning them to the nearest centre and moving the centres. The result depends on the start and on scaling.

## Data preparation and imbalanced classes

Missing values: find out first why they are missing. Delete rows only if there are few. Otherwise fill in the median or the most frequent value, and add a column that marks the gap if the fact that it is missing carries information.

Categories: one-hot encoding creates a column per value and suits few values. Ordinal encoding suits values with an order. Target encoding replaces a value with the mean of the target and leaks easily if it is not calculated within the cross-validation folds.

Scaling: standardisation gives mean zero and standard deviation one, min-max scaling gives a fixed range. Models that use distances or gradients need it, such as k-nearest neighbours, support vector machines and neural networks. Decision trees do not.

Outliers: check whether they are errors or rare real cases before removing them.

Imbalanced classes: choose suitable metrics first. Then weight the rare class more heavily, oversample it, undersample the frequent class, or move the decision threshold. Change only the training data; validation and test data must keep the real distribution. SMOTE creates artificial examples between existing ones and must also happen only inside the training split.

Principal component analysis combines features into fewer independent directions with as much variance as possible.

## Neural networks and training

A neural network consists of layers. Each neuron calculates a weighted sum of its inputs and applies a non-linear activation function such as ReLU. Without this non-linearity, many layers would be equivalent to a single linear one.

Training: the forward pass calculates the prediction, the loss function measures the error, backpropagation calculates the gradient of the loss for each weight with the chain rule, and the optimiser changes the weights a small step against the gradient. The learning rate determines the size of the step. If it is too large, the loss jumps or grows; if it is too small, training takes forever. Mini-batches use a few examples per step. Adam adapts the step size for each weight and is a good default.

With many layers, gradients can become extremely small (vanishing) or large (exploding). ReLU, good initialisation, normalisation layers, residual connections and limiting the gradients help.

Convolutional networks use small filters that are shared over the whole image and recognise patterns regardless of position. Recurrent networks process sequences step by step. Transformers process all positions in parallel with attention, where each position decides which others matter to it.

Transfer learning takes a pre-trained model and adapts it with little data of your own.

## Language models, embeddings and RAG

A large language model predicts the next token, a piece of text, from the previous ones. It was trained on huge amounts of text and then adapted to follow instructions. Temperature controls how random the choice is: low for factual or structured answers, higher for creative ones. The context window limits how much text fits into one request.

An embedding is a vector that represents the meaning of a text. Similar texts have similar vectors, usually compared by cosine similarity. A vector database finds the nearest vectors quickly with an approximate index such as HNSW.

Hallucinations are fluent but false statements. Retrieval-augmented generation, or RAG, reduces them: split documents into chunks, store their embeddings, search for relevant chunks for each question and give them to the model together with the instruction to answer from them and cite them. This also makes new or private knowledge usable without training.

Hybrid search combines semantic search with keyword search such as BM25, because embeddings often miss exact terms, names and codes. A reranker then reads question and text together and sorts the candidates more precisely, but more slowly.

Evaluate retrieval and answers separately: recall at k and mean reciprocal rank for the search, faithfulness to the sources for the answer. Fine-tuning changes style or behaviour; RAG adds knowledge.

Prompt injection is text in a document or input that tries to give the model new instructions. Treat such text as data, limit what the model may do, and validate its output.
