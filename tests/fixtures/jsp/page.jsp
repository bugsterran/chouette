<%@ page contentType="text/html; charset=UTF-8" %>
<%@ taglib prefix="c" uri="http://java.sun.com/jsp/jstl/core" %>
<%@ taglib prefix="fmt" uri="http://java.sun.com/jsp/jstl/fmt" %>
<%@ taglib prefix="my" uri="/WEB-INF/my.tld" %>
<%-- a JSP comment that never reaches the page --%>
<%@ include file="inc/header.jspf" %>
<h1>${user.name}</h1>
<c:if test="${user.admin}"><p class="admin">admin</p></c:if>
<c:choose>
  <c:when test="${status eq 'ACTIVE'}"><span class="on">on</span></c:when>
  <c:otherwise><span class="off">off</span></c:otherwise>
</c:choose>
<ul>
<c:forEach items="${orders}" var="o" varStatus="st">
  <li data-i="${st.index}">${o.title} <c:out value="${o.price}"/><c:if test="${st.last}"> last</c:if></li>
</c:forEach>
</ul>
<c:set var="greet" value="Hello"/>
<p>${greet}</p>
<div class="raw"><c:out value="${note}" escapeXml="false"/></div>
<c:url value="/search" var="u"><c:param name="q" value="${query}"/></c:url><a href="${u}">search</a>
<fmt:setBundle basename="messages"/>
<fmt:message key="title.home"/>
<% int hidden = 1; %>
<%= hidden %>
<my:widget size="2"><b>inner</b></my:widget>
<jsp:include page="/WEB-INF/parts/footer.jsp"/>
