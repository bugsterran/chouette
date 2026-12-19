<%@ page contentType="text/html; charset=UTF-8" %>
<%@ taglib prefix="c" uri="http://java.sun.com/jsp/jstl/core" %>
<%@ taglib prefix="fmt" uri="http://java.sun.com/jsp/jstl/fmt" %>
<%@ taglib prefix="spring" uri="http://www.springframework.org/tags" %>
<%@ taglib prefix="html" uri="/WEB-INF/tld/html.tld" %>
<% String ctx = request.getContextPath(); %>
<html><head>
<meta charset="UTF-8">
<link href="<%=ctx%>/css/app.css" rel="stylesheet" />
<script src="<%=ctx%>/js/app.js"></script>
<script>var a = 1;</script>
</head><body>
<h2><img src="<%=ctx%>/images/ico.gif" width="5" height="7" class="icon"> <spring:message code="label.title"/></h2>
<p title="<spring:message code="label.tip" text="Tip text"/>">x</p>
<a href="<c:url value="/list"/>" class="<my:cls/>">list</a>
<spring:message code="label.var" var="lv"/><span class="lv">${lv}</span>
<a href="<spring:url value="/item"><spring:param name="id" value="${item.id}"/></spring:url>">item</a>
<fmt:formatNumber value="${total}"/> | <fmt:formatDate value="${when}"/>
<p class="expr"><%= ctx %></p>
<html:button property="save" value="Save"/>
</body></html>
